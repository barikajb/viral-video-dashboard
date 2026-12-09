import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from config import settings
from database import init_db
from routers import auth, queue, radar, studio
from services.jobs import start_scheduler

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    task = start_scheduler()
    yield
    if task:
        task.cancel()


app = FastAPI(title="Social Intel Dashboard API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=settings.cors_origin_regex or None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(radar.router)
app.include_router(studio.router)
app.include_router(queue.router)
app.include_router(auth.router)
app.mount("/media", StaticFiles(directory=settings.media_path), name="media")


@app.get("/api/health")
async def health():
    return {"ok": True}
