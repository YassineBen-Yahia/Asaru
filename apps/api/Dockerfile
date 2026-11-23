# API Asaru (FastAPI + pipeline). Construire depuis la racine du dépôt : docker compose build api
# Les modèles locaux (dossier « Tunisian asr model », models/yamnet) et le stockage sont montés par
# docker-compose.yml, jamais copiés dans l'image. Sur processeur seulement : la carte NVIDIA dans un conteneur
# demande le NVIDIA Container Toolkit (non configuré ici).
FROM python:3.11-slim

# ffmpeg/ffprobe : préparation des vidéos, mixage, export. libsndfile : lecture audio (soundfile).
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg libsndfile1 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.9.17 /uv /usr/local/bin/uv

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/app/.venv PATH="/app/.venv/bin:$PATH"

# Extras installés : « local-asr yamnet » par défaut (réglages actuels de settings.yaml). Ajoutez « vision-local »
# pour les concepts SigLIP2 et la recherche des sons par le sens (torch : image bien plus grosse).
ARG EXTRAS="local-asr yamnet"

# Dépendances d'abord (couche mise en cache tant que uv.lock ne change pas), puis le code.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project $(for e in $EXTRAS; do printf -- '--extra %s ' "$e"; done)
COPY asaru ./asaru
COPY config ./config
COPY data ./data
COPY scripts ./scripts
RUN uv sync --locked $(for e in $EXTRAS; do printf -- '--extra %s ' "$e"; done)

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/system')"
CMD ["uvicorn", "asaru.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
