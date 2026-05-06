"""Colleges router"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import text
from app.models.db_session import get_db

router = APIRouter()

@router.get("")
async def list_colleges(
    exam_id: str = Query(...),
    state: str = Query(None),
    college_type: str = Query(None),
    db: Session = Depends(get_db)
):
    q = """
        SELECT c.id, c.name, c.short_name, c.location, c.city, c.state,
               c.college_type, c.naac_grade, c.annual_fee,
               c.state_rank, c.india_rank, c.established,
               c.affiliation, c.placements, c.has_hostel
        FROM colleges c
        JOIN college_exams ce ON ce.college_id = c.id
        WHERE ce.exam_id = :exam_id AND c.is_active = true
    """
    params = {"exam_id": exam_id}
    if state:
        q += " AND c.state = :state"; params["state"] = state
    if college_type and college_type != "all":
        q += " AND c.college_type = :ctype"; params["ctype"] = college_type
    q += " ORDER BY c.state_rank ASC NULLS LAST LIMIT 200"
    rows = db.execute(text(q), params).fetchall()
    return [dict(r._mapping) for r in rows]


@router.get("/{college_id}")
async def college_detail(college_id: str, db: Session = Depends(get_db)):
    row = db.execute(text("SELECT * FROM colleges WHERE id = :id"), {"id": college_id}).fetchone()
    if not row:
        from fastapi import HTTPException
        raise HTTPException(404, "College not found")
    branches = db.execute(text(
        "SELECT * FROM college_branches WHERE college_id = :id"
    ), {"id": college_id}).fetchall()
    return {**dict(row._mapping), "branches": [dict(b._mapping) for b in branches]}


@router.get("/{college_id}/cutoffs")
async def college_cutoffs(
    college_id: str,
    branch: str = Query(...),
    exam_id: str = Query(...),
    db: Session = Depends(get_db)
):
    rows = db.execute(text("""
        SELECT category, year, round_no, opening_rank, closing_rank, seats_allotted
        FROM cutoffs
        WHERE college_id = :cid AND branch = :branch AND exam_id = :exam
        ORDER BY year DESC, round_no ASC
    """), {"cid": college_id, "branch": branch, "exam": exam_id}).fetchall()
    return [dict(r._mapping) for r in rows]
