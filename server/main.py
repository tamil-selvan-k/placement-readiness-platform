from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="AI Placement Readiness Platform API",
    description="Backend API for the AI Placement Readiness & Interview Platform",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root() -> dict[str, Any]:
    return {"status": "ok", "service": "placement-readiness-platform-api"}


@app.get("/health")
async def health() -> dict[str, Any]:
    return {"status": "healthy"}
