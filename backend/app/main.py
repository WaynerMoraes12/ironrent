from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import OperationalError

from . import migrate, observability
from .services import segment
from .services.media import move_legacy_documents
from .api import account, admin, auth, bookings, equipments, health, leads, messages, meta, private_media, reviews, search, tasks, webhooks
from .config import settings
from .db import SessionLocal, engine


class _NoSniffStatic(StaticFiles):
    """Arquivo enviado por usuário nunca é interpretado como outro tipo (ex.: HTML) pelo navegador."""

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response


def create_app(create_tables: bool = True, warm_up_models: bool = True) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if create_tables:
            migrate.upgrade(engine)  # cria ou atualiza o esquema
            with SessionLocal() as db:
                move_legacy_documents(db)
        if warm_up_models:
            segment.warm_up()  # a primeira foto não espera o modelo carregar
        yield

    observability.configure_logging()
    app = FastAPI(title="IronRent API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(observability.RequestContextMiddleware)  # mede e marca tudo
    app.add_middleware(  # por fora do anterior: até o 500 com o código do suporte leva CORS
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    @app.exception_handler(OperationalError)
    async def busy_database(_request, exc: OperationalError):
        if "locked" in str(exc.orig).lower() or "busy" in str(exc.orig).lower():
            return JSONResponse(
                {"detail": "Servidor ocupado agora. Tente de novo em alguns segundos."}, status_code=503,
                headers={"Retry-After": "2"},
            )
        raise exc

    for r in (
        health.router, auth.router, account.router, leads.router, meta.router, search.router, equipments.router, bookings.router, messages.router, reviews.router, admin.router,
        private_media.router, webhooks.router, tasks.router,
    ):
        app.include_router(r, prefix=settings.api_prefix)

    if settings.storage == "disk":  # no Blob, as fotos e vídeos públicos têm endereço próprio
        settings.media_dir.mkdir(parents=True, exist_ok=True)
        app.mount(f"{settings.api_prefix}/media", _NoSniffStatic(directory=settings.media_dir), name="media")
    return app


app = create_app()
