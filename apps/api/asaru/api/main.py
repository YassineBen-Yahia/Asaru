"""ASGI entry point: `uvicorn asaru.api.main:app --reload` (from apps/api)."""

import logging

from asaru.api.app import create_app

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

app = create_app()
