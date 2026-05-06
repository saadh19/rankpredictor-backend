"""Analytics API — powers the Admin Dashboard"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import text
from app.models.db_session import get_db
from datetime import datetime, timedelta

router = APIRouter()


@router.get("/summary")
async def get_summary(db: Session = Depends(get_db)):
    """Today's stats vs yesterday"""
    today = datetime.utcnow().date()
    yesterday = today - timedelta(days=1)

    def day_stats(date):
        row = db.execute(text("""
            SELECT COUNT(*) as searches,
                   COUNT(DISTINCT session_id) as visitors
            FROM search_logs
            WHERE DATE(created_at) = :date
        """), {"date": date}).fetchone()
        downloads = db.execute(text("""
            SELECT COUNT(*) FROM download_logs WHERE DATE(created_at) = :date
        """), {"date": date}).scalar()
        ai_queries = db.execute(text("""
            SELECT COUNT(*) FROM ai_query_logs WHERE DATE(created_at) = :date
        """), {"date": date}).scalar()
        return {
            "visitors": row.visitors or 0,
            "searches": row.searches or 0,
            "downloads": downloads or 0,
            "ai_queries": ai_queries or 0,
        }

    return {
        "today": day_stats(today),
        "yesterday": day_stats(yesterday),
    }


@router.get("/weekly")
async def weekly_visitors(db: Session = Depends(get_db)):
    rows = db.execute(text("""
        SELECT DATE(created_at) as day, COUNT(DISTINCT session_id) as visitors
        FROM search_logs
        WHERE created_at >= NOW() - INTERVAL '7 days'
        GROUP BY DATE(created_at)
        ORDER BY day ASC
    """)).fetchall()
    return [{"day": str(r.day), "visitors": r.visitors} for r in rows]


@router.get("/top-exams")
async def top_exams(db: Session = Depends(get_db)):
    rows = db.execute(text("""
        SELECT exam_id, COUNT(*) as count
        FROM search_logs
        WHERE created_at >= NOW() - INTERVAL '7 days'
        GROUP BY exam_id ORDER BY count DESC LIMIT 10
    """)).fetchall()
    return [{"exam": r.exam_id, "count": r.count} for r in rows]


@router.get("/top-categories")
async def top_categories(db: Session = Depends(get_db)):
    rows = db.execute(text("""
        SELECT category, COUNT(*) as count
        FROM search_logs
        WHERE created_at >= NOW() - INTERVAL '7 days'
        GROUP BY category ORDER BY count DESC LIMIT 15
    """)).fetchall()
    return [{"category": r.category, "count": r.count} for r in rows]


@router.get("/rank-ranges")
async def rank_ranges(db: Session = Depends(get_db)):
    rows = db.execute(text("""
        SELECT
          CASE
            WHEN rank_or_score <= 10000  THEN '1–10K'
            WHEN rank_or_score <= 30000  THEN '10K–30K'
            WHEN rank_or_score <= 60000  THEN '30K–60K'
            WHEN rank_or_score <= 90000  THEN '60K–90K'
            WHEN rank_or_score <= 120000 THEN '90K–120K'
            ELSE '120K+'
          END as range_label,
          COUNT(*) as count
        FROM search_logs
        WHERE created_at >= NOW() - INTERVAL '7 days'
        GROUP BY range_label ORDER BY MIN(rank_or_score)
    """)).fetchall()
    return [{"range": r.range_label, "count": r.count} for r in rows]


@router.get("/live")
async def live_users(db: Session = Depends(get_db)):
    count = db.execute(text("""
        SELECT COUNT(DISTINCT session_id) FROM search_logs
        WHERE created_at >= NOW() - INTERVAL '5 minutes'
    """)).scalar()
    recent = db.execute(text("""
        SELECT exam_id, rank_or_score, category, city, created_at
        FROM search_logs ORDER BY created_at DESC LIMIT 20
    """)).fetchall()
    return {
        "live_count": count or 0,
        "recent_searches": [
            {"exam": r.exam_id, "rank": r.rank_or_score,
             "category": r.category, "city": r.city or "Unknown",
             "time_ago": _time_ago(r.created_at)}
            for r in recent
        ]
    }


def _time_ago(dt: datetime) -> str:
    diff = (datetime.utcnow() - dt).seconds
    if diff < 60: return f"{diff}s ago"
    if diff < 3600: return f"{diff//60}m ago"
    return f"{diff//3600}h ago"


@router.get("/hourly")
async def hourly_traffic(db: Session = Depends(get_db)):
    rows = db.execute(text("""
        SELECT EXTRACT(HOUR FROM created_at) as hour, COUNT(*) as count
        FROM search_logs WHERE DATE(created_at) = CURRENT_DATE
        GROUP BY hour ORDER BY hour
    """)).fetchall()
    return [{"hour": int(r.hour), "count": r.count} for r in rows]
