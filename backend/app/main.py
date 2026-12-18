from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from . import models
from .services import segment
from .api import admin, auth, bookings, equipments, health, meta, search
from .config import settings
from .db import engine


def create_app(create_tables: bool = True, warm_up_models: bool = True) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if create_tables:
            models.Base.metadata.create_all(engine)
        if warm_up_models:
            segment.warm_up()  # a primeira foto não espera o modelo carregar
        yield

    app = FastAPI(title="Argila API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for r in (health.router, auth.router, meta.router, search.router, equipments.router, bookings.router, admin.router):
        app.include_router(r)

    settings.media_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/media", StaticFiles(directory=settings.media_dir), name="media")
    return app


app = create_app()
