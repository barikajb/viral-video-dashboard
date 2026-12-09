"""Thin wrappers around Gemini (google-genai) and Groq for structured JSON + transcription."""
import asyncio
import json
import logging
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from config import settings

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


class AIUnavailable(RuntimeError):
    pass


def _schema_instructions(schema: type[BaseModel]) -> str:
    return (
        "Respond with ONLY a single JSON object (no markdown fences) that validates against this JSON Schema:\n"
        + json.dumps(schema.model_json_schema(), indent=1)
    )


def _parse(schema: type[T], text: str) -> T:
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[text.find("{"):]
    start, end = text.find("{"), text.rfind("}")
    return schema.model_validate_json(text[start : end + 1])


async def gemini_json(prompt: str, schema: type[T], images: list[bytes] | None = None, audio: bytes | None = None) -> T:
    if not settings.gemini_api_key:
        raise AIUnavailable("GEMINI_API_KEY not set")
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=settings.gemini_api_key)
    parts: list = [types.Part.from_bytes(data=img, mime_type="image/jpeg") for img in (images or [])]
    if audio:
        parts.append(types.Part.from_bytes(data=audio, mime_type="audio/mp3"))
    parts.append(prompt + "\n\n" + _schema_instructions(schema))

    resp = await client.aio.models.generate_content(
        model=settings.gemini_model,
        contents=parts,
        config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.5),
    )
    return _parse(schema, resp.text or "")


async def groq_json(prompt: str, schema: type[T]) -> T:
    if not settings.groq_api_key:
        raise AIUnavailable("GROQ_API_KEY not set")
    from groq import AsyncGroq

    client = AsyncGroq(api_key=settings.groq_api_key)
    resp = await client.chat.completions.create(
        model=settings.groq_text_model,
        temperature=0.7,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": "You are a short-form social video strategist. " + _schema_instructions(schema)},
            {"role": "user", "content": prompt},
        ],
    )
    return _parse(schema, resp.choices[0].message.content or "")


async def structured(
    prompt: str,
    schema: type[T],
    *,
    images: list[bytes] | None = None,
    audio: bytes | None = None,
    prefer: str = "gemini",
    retries: int = 3,
) -> T:
    """Call the preferred provider, falling back to the other one. Multimodal input requires Gemini."""
    order = ["gemini", "groq"] if prefer == "gemini" else ["groq", "gemini"]
    errors: dict[str, str] = {}
    for provider in order:
        model = settings.gemini_model if provider == "gemini" else settings.groq_text_model
        for attempt in range(retries):
            try:
                if provider == "gemini":
                    return await gemini_json(prompt, schema, images, audio)
                # Groq is text-only: describe that frames were unavailable
                return await groq_json(prompt, schema)
            except AIUnavailable as e:
                errors[provider] = str(e)
                break
            except ValidationError as e:
                errors[provider] = f"{model} returned invalid JSON"
                log.warning("%s returned invalid JSON (attempt %s): %s", provider, attempt + 1, e)
            except Exception as e:  # rate limits, transient network errors
                errors[provider] = f"{model}: {str(e)[:300]}"
                log.warning("%s call failed (attempt %s): %s", provider, attempt + 1, e)
                if "404" in str(e) or "NOT_FOUND" in str(e) or "model_not_found" in str(e):
                    break  # retired/unknown model: retrying won't help
                await asyncio.sleep(2 ** attempt * 3)
    raise RuntimeError("All AI providers failed:\n" + "\n".join(f"- {p}: {m}" for p, m in errors.items()))


async def transcribe(audio_path: Path) -> str:
    """Groq Whisper transcription. Returns '' if Groq isn't configured (caller can pass audio to Gemini instead)."""
    if not settings.groq_api_key or not audio_path.exists() or audio_path.stat().st_size < 1000:
        return ""
    from groq import AsyncGroq

    client = AsyncGroq(api_key=settings.groq_api_key)
    try:
        resp = await client.audio.transcriptions.create(
            file=(audio_path.name, audio_path.read_bytes()),
            model=settings.groq_whisper_model,
        )
        return (resp.text or "").strip()
    except Exception as e:
        log.warning("Groq transcription failed: %s", e)
        return ""
