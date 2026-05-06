"""
RankPredictor.in — FastAPI Backend
Full production API for college prediction engine
"""
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import time

from app.routers import predict, colleges, analytics, admin, scraper

app = FastAPI(
    title="RankPredictor.in API",
    description="AI-powered college predictor for Indian entrance exams",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
)

# ── CORS — allow your Vercel frontend ───────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://rankpredictor.in",
        "https://www.rankpredictor.in",
        "https://*.vercel.app",
        "http://localhost:3000",
        "http://localhost:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── REQUEST TIMING MIDDLEWARE ────────────────────────────────
@app.middleware("http")
async def add_timing(request: Request, call_next):
    start = time.time()
    response = await call_next(request)
    response.headers["X-Process-Time"] = str(round(time.time() - start, 4))
    return response

# ── ANALYTICS MIDDLEWARE (log every request) ─────────────────
@app.middleware("http")
async def log_analytics(request: Request, call_next):
    response = await call_next(request)
    # In production: log to DB — path, method, ip, timestamp, status
    return response

# ── ROUTERS ──────────────────────────────────────────────────
app.include_router(predict.router,   prefix="/api/predict",   tags=["Prediction"])
app.include_router(colleges.router,  prefix="/api/colleges",  tags=["Colleges"])
app.include_router(analytics.router, prefix="/api/analytics", tags=["Analytics"])
app.include_router(admin.router,     prefix="/api/admin",     tags=["Admin"])
app.include_router(scraper.router,   prefix="/api/scraper",   tags=["Scraper"])

# ── HEALTH CHECK ─────────────────────────────────────────────
@app.get("/")
async def root():
    return {"status": "ok", "app": "RankPredictor.in API", "version": "1.0.0"}

@app.get("/api/health")
async def health():
    return {"status": "healthy", "timestamp": time.time()}
