"""Serve the real FastAPI app on the disposable live P0-05 database for UI inspection."""

import os

os.environ["GEMINI_API_KEY"] = ""

import uvicorn

from app.main import app

uvicorn.run(app, host="127.0.0.1", port=8008, lifespan="off")
