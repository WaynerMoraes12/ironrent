# Contexto de build: raiz do repositório (precisa de engine/ e backend/).
FROM python:3.13-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1

RUN apt-get update \
 && apt-get install -y --no-install-recommends build-essential \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /srv

# 1) Motor C++ (compilado aqui com g++ via scikit-build-core + pybind11)
COPY engine/ engine/
RUN pip install ./engine

# 2) API
COPY backend/ backend/
RUN pip install ./backend

WORKDIR /srv/backend
ENV ARGILA_DATABASE_URL=sqlite:////data/argila.db ARGILA_MEDIA_DIR=/data/media
VOLUME ["/data"]
EXPOSE 8000

RUN useradd --create-home argila && mkdir -p /data && chown argila /data
USER argila

CMD ["sh", "-c", "if [ \"$ARGILA_SEED_DEMO\" = \"1\" ]; then python seed.py; fi && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
