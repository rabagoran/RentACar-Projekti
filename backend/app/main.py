"""
RentACar API – pika hyrëse.

    uvicorn app.main:app --reload

Hap http://localhost:8000 për faqen dhe http://localhost:8000/docs për dokumentimin e API-së.
"""
import logging

import pyodbc
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import config
from .damage import model_detector
from .routes import account, admin, fleet, inspections, public, reviews

logging.basicConfig(level=logging.INFO)

app = FastAPI(
    title="RentACar API",
    description="Sistem inteligjent për Rent a Car – rezervime, rekomandime dhe detektim i dëmtimeve me foto.",
    version="1.0",
)

# Lejon frontin edhe kur hapet direkt nga skedari (file://) ose nga Live Server.
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def revalidate_static_files(request: Request, call_next):
    """Shfletuesi e kontrollon gjithmonë versionin e ri të HTML/CSS/JS (pa këtë, pas ndryshimeve
    duhej Ctrl+F5). Skedarët që nuk kanë ndryshuar kthehen përsëri nga cache me 304."""
    response = await call_next(request)
    if not request.url.path.startswith(("/api", "/uploads")):
        response.headers.setdefault("Cache-Control", "no-cache")
    return response


@app.exception_handler(pyodbc.Error)
async def database_error(request: Request, exc: pyodbc.Error):
    logging.exception("Database error")
    return JSONResponse(status_code=500, content={"detail": "Database error."})


@app.get("/api/health")
def health():
    return {"status": "ok", "ai_verification": config.AI_VERIFICATION, "damage_model": model_detector.status()}


app.include_router(public.router)
app.include_router(admin.router)
app.include_router(inspections.router)
app.include_router(account.router)
app.include_router(reviews.router)
app.include_router(fleet.router)

app.mount("/uploads", StaticFiles(directory=config.UPLOAD_DIR), name="uploads")
app.mount("/", StaticFiles(directory=config.FRONTEND_DIR, html=True), name="frontend")
