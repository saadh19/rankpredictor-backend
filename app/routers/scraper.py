"""Scraper trigger router"""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Header
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.models.db_session import get_db
from app.models.database import ScraperRun
from datetime import datetime
import os, logging

router = APIRouter()
logger = logging.getLogger(__name__)
ADMIN_KEY = os.getenv("ADMIN_SECRET_KEY", "changeme")

class ScrapeRequest(BaseModel):
    exam_id: str
    years: list[int]
    rounds: list[int] = [1, 2, 3]

def verify_admin(x_admin_key: str = Header(...)):
    if x_admin_key != ADMIN_KEY:
        raise HTTPException(403, "Invalid admin key")

def run_scrape(exam_id: str, years: list[int], rounds: list[int], db: Session):
    run = ScraperRun(exam_id=exam_id, year=years[0], round_no=rounds[0], status="running", started_at=datetime.utcnow())
    db.add(run); db.commit()
    try:
        if exam_id == "ts_eamcet":
            from app.scrapers.ts_eamcet import scrape_ts_eamcet, save_to_csv
            records = scrape_ts_eamcet(years=years, rounds=rounds)
            save_to_csv(records)
            run.records_added = len(records)
        elif exam_id == "jee_main":
            from app.scrapers.ts_eamcet import scrape_josaa, save_to_csv
            records = scrape_josaa(years=years, rounds=rounds)
            save_to_csv(records)
            run.records_added = len(records)
        run.status = "done"
    except Exception as e:
        run.status = "failed"; run.notes = str(e)
        logger.error(f"Scraper failed: {e}")
    run.finished_at = datetime.utcnow()
    db.commit()

@router.post("/run", dependencies=[Depends(verify_admin)])
async def trigger_scrape(req: ScrapeRequest, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    background_tasks.add_task(run_scrape, req.exam_id, req.years, req.rounds, db)
    return {"message": f"Scraper started for {req.exam_id}", "years": req.years, "rounds": req.rounds}
