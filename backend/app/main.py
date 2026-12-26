# backend/app/main.py
from fastapi import FastAPI
from app.logging_config import configure_logging

configure_logging()

app = FastAPI(title="LORDAM CyberShield Enterprise API", version="1.0.0-fase1")

@app.get("/healthz")
async def healthz():
    return {"status": "ok"}
