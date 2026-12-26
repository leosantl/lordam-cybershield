# backend/app/main.py
from fastapi import FastAPI, Response
from app.logging_config import configure_logging
from app.database import check_db_connection

configure_logging()

app = FastAPI(title="LORDAM CyberShield Enterprise API", version="1.0.0-fase1")

@app.get("/healthz")
async def healthz():
    return {"status": "ok"}

@app.get("/readyz")
async def readyz(response: Response):
    try:
        await check_db_connection()
        return {"status": "ok"}
    except Exception:
        response.status_code = 503
        return {"status": "unavailable"}
