# Asaru : apps/api (FastAPI, Python) + apps/web (Next.js, pnpm).
# Fonctionne sous Linux, macOS et Git Bash (Windows).

# Python : uv (https://docs.astral.sh/uv/) installe les dépendances figées par apps/api/uv.lock dans apps/api/.venv.
# `uv sync` retire les extras non demandés : passez-les tous à la fois, par exemple
#   make setup EXTRAS="dev local-asr gpu yamnet vision-local"   (transcription locale sur carte NVIDIA + YAMNet
#   + concepts visuels SigLIP2 et recherche des sons par le sens)
EXTRAS ?= dev
API = apps/api
WEB = apps/web
VENV = $(API)/.venv
BIN = $(if $(wildcard $(VENV)/Scripts),$(VENV)/Scripts,$(VENV)/bin)

.PHONY: setup api demo web dev test lint coverage hooks test-video

setup:
	cd $(API) && uv sync $(foreach e,$(EXTRAS),--extra $(e))
	@test -f $(API)/.env || cp $(API)/.env.example $(API)/.env
	cd $(WEB) && pnpm install
	@echo "Renseignez GROQ_API_KEY dans $(API)/.env (ou lancez 'make demo' pour le mode simulé)."

# API sur http://localhost:8000 (modèles réels, selon config/settings.yaml)
api:
	cd $(API) && $(CURDIR)/$(BIN)/python -m uvicorn asaru.api.main:app --reload --port 8000

# API en mode simulé : aucune clé, aucun modèle appelé
demo:
	cd $(API) && ASARU_FAKE=1 $(CURDIR)/$(BIN)/python -m uvicorn asaru.api.main:app --reload --port 8000

# Interface sur http://localhost:3000
web:
	cd $(WEB) && pnpm dev

# Les deux à la fois (Ctrl+C arrête tout)
dev:
	$(MAKE) -j2 api web

test:
	cd $(API) && $(CURDIR)/$(BIN)/python -m pytest -q
	cd $(WEB) && pnpm typecheck
	cd $(WEB) && pnpm test

lint:
	cd $(API) && $(CURDIR)/$(BIN)/python -m ruff check asaru scripts tests
	cd $(API) && $(CURDIR)/$(BIN)/python -m mypy
	cd $(WEB) && pnpm lint

# Tests de l'API avec la couverture du code (lignes non couvertes affichées)
coverage:
	cd $(API) && $(CURDIR)/$(BIN)/python -m pytest -q --cov

# Hooks avant commit (une fois par clone)
hooks:
	cd $(API) && $(CURDIR)/$(BIN)/python -m pre_commit install

# Vidéo de test de 30 s (mire + sinusoïde) à importer depuis l'interface
test-video:
	@mkdir -p $(API)/samples
	ffmpeg -y -loglevel error -f lavfi -i testsrc2=duration=30:size=1280x720:rate=25 \
	  -f lavfi -i sine=frequency=330:duration=30 -c:v libx264 -pix_fmt yuv420p \
	  -c:a aac -shortest $(API)/samples/test30s.mp4
	@echo "$(API)/samples/test30s.mp4 créé"
