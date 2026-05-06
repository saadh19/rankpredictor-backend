"""
Prediction API Router
POST /api/predict → returns all college-branch predictions
"""
from fastapi import APIRouter, Depends, HTTPException, Request, BackgroundTasks
from pydantic import BaseModel, Field, validator
from typing import Optional
from sqlalchemy.orm import Session

from app.models.db_session import get_db
from app.models.database import SearchLog
from app.utils.prediction_engine import run_prediction
import uuid, time

router = APIRouter()


# ── REQUEST SCHEMA ────────────────────────────────────────────
class PredictRequest(BaseModel):
    exam_id:      str = Field(..., example="ts_eamcet")
    rank:         float = Field(..., gt=0, example=65000)
    category:     str = Field(..., example="BC-E")
    branches:     list[str] = Field(..., min_items=1, max_items=10)
    college_type: Optional[str] = Field("all", example="all")
    home_state:   Optional[str] = Field(None, example="TS")
    is_score:     Optional[bool] = Field(False)

    @validator("branches")
    def validate_branches(cls, v):
        allowed = {"CSE","CSE-AI","CSE-DS","CSE-CS","IT","ECE","EEE","MECH","CIVIL",
                   "CHEM","AERO","BIOTECH","META","FOOD","MINING","ISE","BME",
                   "MATHS_COMP","ENGG_PHYS","MBA","MCA","MBBS","BDS","BAMS",
                   "BHMS","BVSC","BPHARM","PHARM_D","BSC_AGRI","BSC_HORT","BSC_FISH",
                   "BSC_CS","BSC_MATH","BA_ECON","BCOM","BBA","BSC_BIO",
                   "ME_CSE","ME_ECE","ME_MECH","ME_CIVIL","ME_EEE","ME_CHEM","MTECH"}
        for b in v:
            if b not in allowed:
                raise ValueError(f"Invalid branch: {b}")
        return v

    @validator("category")
    def validate_category(cls, v):
        allowed = {"OC","OBC","OBC-NCL","SC","ST","EWS","BC-A","BC-B","BC-C","BC-D",
                   "BC-E","PWD","NRI","SPORTS","DS","CAT-1","CAT-2A","CAT-2B","CAT-3A",
                   "CAT-3B","NT-A","NT-B","NT-C","NT-D","VJ","SBC","MBC","BC","SCA",
                   "OBC-A","OBC-B","SEBC","OEC"}
        if v not in allowed:
            raise ValueError(f"Invalid category: {v}")
        return v


# ── BACKGROUND: LOG SEARCH ────────────────────────────────────
def log_search(
    db: Session, req: PredictRequest,
    result_count: int, safe: int, moderate: int, reach: int,
    session_id: str, ip: str, user_agent: str
):
    try:
        log = SearchLog(
            session_id=session_id,
            exam_id=req.exam_id,
            rank_or_score=req.rank,
            category=req.category,
            branches=req.branches,
            college_type=req.college_type,
            home_state=req.home_state,
            result_count=result_count,
            safe_count=safe,
            moderate_count=moderate,
            reach_count=reach,
            ip_address=ip[:50] if ip else None,
            user_agent=user_agent[:500] if user_agent else None,
        )
        db.add(log)
        db.commit()
    except Exception:
        pass  # never crash the main request due to logging failure


# ── MAIN PREDICT ENDPOINT ─────────────────────────────────────
@router.post("")
async def predict(
    req: PredictRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """
    Main prediction endpoint.
    Input: exam, rank, category, branches
    Output: sorted list of all college-branch options with probability
    """
    start = time.time()

    try:
        results = run_prediction(
            db=db,
            exam_id=req.exam_id,
            student_rank=req.rank,
            category=req.category,
            branches=req.branches,
            college_type=req.college_type,
            home_state=req.home_state,
            is_score=req.is_score,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Prediction engine error: {str(e)}")

    safe     = sum(1 for r in results if r["chance"] == "safe")
    moderate = sum(1 for r in results if r["chance"] == "moderate")
    reach    = sum(1 for r in results if r["chance"] == "reach")

    session_id = request.headers.get("X-Session-ID", str(uuid.uuid4()))
    ip = request.client.host if request.client else "unknown"
    ua = request.headers.get("user-agent", "")

    # Log in background — don't block response
    background_tasks.add_task(
        log_search, db, req, len(results), safe, moderate, reach, session_id, ip, ua
    )

    return {
        "success": True,
        "total": len(results),
        "safe": safe,
        "moderate": moderate,
        "reach": reach,
        "processing_ms": round((time.time() - start) * 1000),
        "params": {
            "exam": req.exam_id,
            "rank": req.rank,
            "category": req.category,
            "branches": req.branches,
            "is_score": req.is_score,
        },
        "results": results,
    }


# ── QUICK STATS (for landing page counter) ───────────────────
@router.get("/stats/{exam_id}")
async def exam_stats(exam_id: str, db: Session = Depends(get_db)):
    """Return quick stats about an exam — college count, branch count etc."""
    from sqlalchemy import text
    row = db.execute(text("""
        SELECT
            COUNT(DISTINCT c.id)  AS college_count,
            COUNT(DISTINCT cb.branch) AS branch_count,
            COUNT(c2.id) AS cutoff_count
        FROM colleges c
        JOIN college_exams ce ON ce.college_id = c.id AND ce.exam_id = :exam_id
        JOIN college_branches cb ON cb.college_id = c.id AND cb.exam_id = :exam_id
        LEFT JOIN cutoffs c2 ON c2.college_id = c.id AND c2.exam_id = :exam_id
    """), {"exam_id": exam_id}).fetchone()

    if not row:
        raise HTTPException(status_code=404, detail="Exam not found")

    return {
        "exam_id": exam_id,
        "college_count": row.college_count,
        "branch_count": row.branch_count,
        "cutoff_count": row.cutoff_count,
    }
