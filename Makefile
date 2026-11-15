PY ?= python3.11
VENV = .venv
BIN = $(VENV)/bin

.PHONY: setup test lint run-example test-video

setup:
	$(PY) -m venv $(VENV)
	$(BIN)/pip install -e ".[dev]"
	@test -f .env || cp .env.example .env
	@echo "Pensez à renseigner GROQ_API_KEY dans .env"

test:
	$(BIN)/pytest -q

lint:
	$(BIN)/ruff check asaru scripts tests

# Vidéo de test de 5 s (mire + sinusoïde), utile sans samples/scene1.mp4
test-video:
	@mkdir -p samples
	ffmpeg -y -loglevel error -f lavfi -i testsrc=duration=5:size=640x360:rate=25 \
	  -f lavfi -i sine=frequency=440:duration=5 -c:v libx264 -pix_fmt yuv420p \
	  -c:a aac -shortest samples/test5s.mp4
	@echo "samples/test5s.mp4 créé"

# Exemple complet hors ligne (fournisseurs simulés)
run-example: test-video
	$(BIN)/python scripts/run_pipeline.py samples/test5s.mp4 --modules subtitles,culture,foley,sme --fake --project exemple
	$(BIN)/python scripts/run_pipeline.py --project exemple --approve-all
	$(BIN)/python scripts/run_pipeline.py --project exemple --export
