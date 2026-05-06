"""Admin router"""
from fastapi import APIRouter, Depends, HTTPException, Header
from sqlalchemy.orm import Session
from sqlalchemy import text
from app.models.db_session import get_db
import os

router = APIRouter()

ADMIN_KEY = os.getenv("ADMIN_SECRET_KEY", "changeme_in_production")

def verify_admin(x_admin_key: str = Header(...)):
    if x_admin_key != ADMIN_KEY:
        raise HTTPException(status_code=403, detail="Invalid admin key")

@router.get("/db-stats", dependencies=[Depends(verify_admin)])
async def db_stats(db: Session = Depends(get_db)):
    tables = ["colleges","college_branches","cutoffs","search_logs","download_logs","ai_query_logs"]
    stats = {}
    for t in tables:
        count = db.execute(text(f"SELECT COUNT(*) FROM {t}")).scalar()
        stats[t] = count
    return stats

@router.get("/scraper-runs", dependencies=[Depends(verify_admin)])
async def scraper_runs(db: Session = Depends(get_db)):
    rows = db.execute(text(
        "SELECT * FROM scraper_runs ORDER BY started_at DESC LIMIT 50"
    )).fetchall()
    return [dict(r._mapping) for r in rows]
