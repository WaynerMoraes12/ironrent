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

# 2) API, com o recorte de fundo (rembg). O modelo (~180 MB) é baixado no build
#    para a primeira foto não esperar o download.
ENV U2NET_HOME=/srv/models
COPY backend/ backend/
RUN pip install "./backend[recorte]" \
 && python -c "from rembg import new_session; new_session('isnet-general-use')" \
 && chmod -R a+rX /srv/models

WORKDIR /srv/backend
ENV IRONRENT_DATABASE_URL=sqlite:////data/ironrent.db IRONRENT_MEDIA_DIR=/data/media IRONRENT_PRIVATE_MEDIA_DIR=/data/media_private
VOLUME ["/data"]
EXPOSE 8000

RUN useradd --create-home ironrent && mkdir -p /data && chown ironrent /data
USER ironrent

# IRONRENT_TRUSTED_PROXIES: IP do proxy (nginx) na frente da API; só dele o X-Forwarded-For é aceito.
CMD ["sh", "-c", "if [ \"$IRONRENT_SEED_DEMO\" = \"1\" ]; then python seed.py; fi && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips \"${IRONRENT_TRUSTED_PROXIES:-127.0.0.1}\""]
