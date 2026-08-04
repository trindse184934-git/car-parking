from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from app.config.settings import settings
from app.routers import auth
from app.routers import users
from app.routers import admin
from app.routers import parking
from app.routers import bookings
from app.routers import gates
from app.routers import vehicles
from app.routers import uploads
from app.ai.router import router as ai_router

app = FastAPI(
    title="Smart Parking API"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.CORS_ORIGINS.split(",") if origin.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory=Path(__file__).resolve().parents[1] / "static"), name="static")


@app.get("/")
def root():

    return {
        "message":"Smart Parking API Running"
    }


@app.get("/health", tags=["System"])
def health():
    return {"status": "ok", "service": "smart-parking-api"}

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(admin.router)
app.include_router(parking.router)
app.include_router(bookings.router)
app.include_router(gates.router)
app.include_router(vehicles.router)
app.include_router(uploads.router)
app.include_router(ai_router)
