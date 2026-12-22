from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routers import auth, biometrics, recommendation, wardrobe
from app.core.database import engine, Base
from app.core.migrations import run_migrations

@asynccontextmanager
async def lifespan(app: FastAPI):
    # on startup: ensure base metadata exists and apply explicit schema migrations
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    run_migrations()
    yield
    # on shutdown
    # (no shutdown events in the original code)

app = FastAPI(title="iWARDROBE API", version="3.0.0", lifespan=lifespan)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:3001"],  # Next.js default ports
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, tags=["auth"])
app.include_router(biometrics.router, tags=["biometrics"])
app.include_router(recommendation.router, tags=["recommendations"])
app.include_router(wardrobe.router, tags=["wardrobe"])

@app.get("/")
async def root():
    return {"message": "Welcome to iWARDROBE API v3.0"}
