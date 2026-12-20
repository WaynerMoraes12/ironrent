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
# Padrões para rodar a imagem sozinha: SQLite e arquivos em /data. Na Vercel, o DATABASE_URL do Neon
# substitui o padrão e os arquivos vão ao Blob (IRONRENT_STORAGE=blob).
ENV PORT=8000 DATABASE_URL=sqlite:////data/ironrent.db IRONRENT_MEDIA_DIR=/data/media IRONRENT_PRIVATE_MEDIA_DIR=/data/media_private
EXPOSE 8000

RUN useradd --create-home ironrent && mkdir -p /data && chown ironrent /data
USER ironrent

# PORT: porta de escuta (a Vercel define; padrão 8000).
# IRONRENT_TRUSTED_PROXIES: quem pode informar o IP do cliente (X-Forwarded-For). Atrás de nginx, o IP
# dele; na Vercel, "*" (o contêiner só recebe tráfego pela rede da Vercel).
# IRONRENT_SEED_DEMO=1: cria os dados de exemplo (uma vez; ver seed.py para a regra da senha).
CMD ["sh", "-c", "if [ \"$IRONRENT_SEED_DEMO\" = \"1\" ]; then python seed.py; fi && exec uvicorn app.main:app --host 0.0.0.0 --port \"${PORT:-8000}\" --proxy-headers --forwarded-allow-ips \"${IRONRENT_TRUSTED_PROXIES:-127.0.0.1}\""]
