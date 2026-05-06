"""
Prediction Engine — RankPredictor.in
Core AI logic: rank → college-branch probability calculation
Uses 5-year historical cutoff data with trend analysis
"""
from typing import Optional
from sqlalchemy.orm import Session
from sqlalchemy import text
import statistics


def get_closing_ranks(
    db: Session,
    college_id: str,
    exam_id: str,
    branch: str,
    category: str,
    years: int = 5,
) -> list[dict]:
    """Fetch last N years of closing ranks for a college-branch-category"""
    result = db.execute(text("""
        SELECT year, round_no, opening_rank, closing_rank, opening_score, closing_score, seats_allotted
        FROM cutoffs
        WHERE college_id = :college_id
          AND exam_id    = :exam_id
          AND branch     = :branch
          AND category   = :category
          AND year       >= (SELECT MAX(year) FROM cutoffs WHERE exam_id = :exam_id) - :years
        ORDER BY year DESC, round_no ASC
    """), {
        "college_id": college_id,
        "exam_id": exam_id,
        "branch": branch,
        "category": category,
        "years": years - 1,
    })
    return [dict(row._mapping) for row in result]


def get_category_fallback(category: str) -> list[str]:
    """
    If data for category not found, try related categories.
    E.g. BC-E → BC-D → BC-C → OBC → OC
    """
    fallback_map = {
        "BC-E": ["BC-D", "BC-C", "BC-B", "BC-A", "OBC", "OC"],
        "BC-D": ["BC-C", "BC-B", "BC-A", "OBC", "OC"],
        "BC-C": ["BC-B", "BC-A", "OBC", "OC"],
        "BC-B": ["BC-A", "OBC", "OC"],
        "BC-A": ["OBC", "OC"],
        "OBC-NCL": ["OBC", "OC"],
        "EWS":  ["OC"],
        "NT-A": ["OBC", "OC"],
        "NT-B": ["OBC", "OC"],
        "NT-C": ["OBC", "OC"],
        "NT-D": ["OBC", "OC"],
        "CAT-1": ["SC", "OC"],
        "CAT-2A": ["OBC", "OC"],
        "CAT-2B": ["OBC", "OC"],
        "CAT-3A": ["OC"],
        "CAT-3B": ["OC"],
        "MBC": ["OBC", "OC"],
        "SBC": ["OBC", "OC"],
        "OEC": ["OBC", "OC"],
        "SEBC": ["OBC", "OC"],
        "OBC-A": ["OBC", "OC"],
        "OBC-B": ["OBC", "OC"],
        "SCA": ["SC"],
    }
    return fallback_map.get(category, ["OC"])


def calculate_trend(closing_ranks: list[int]) -> float:
    """
    Calculate year-over-year trend of cutoffs.
    Positive = getting harder (ranks going up = tougher)
    Negative = getting easier
    Returns average annual change as percentage
    """
    if len(closing_ranks) < 2:
        return 0.0
    changes = []
    for i in range(1, len(closing_ranks)):
        if closing_ranks[i] > 0:
            pct = (closing_ranks[i-1] - closing_ranks[i]) / closing_ranks[i] * 100
            changes.append(pct)
    return statistics.mean(changes) if changes else 0.0


def predict_probability(
    student_rank: float,
    closing_ranks_by_year: list[dict],   # [{year, round_no, closing_rank}]
    is_score: bool = False,
) -> dict:
    """
    Core prediction algorithm.
    
    For rank-based: lower rank = better (rank 1 is best)
    For score-based (NEET): higher score = better
    
    Returns:
        chance: "safe" | "moderate" | "reach" | None
        probability: 0-100
        confidence: "high" | "medium" | "low" (based on data quality)
        trend: "improving" | "stable" | "tougher"
        analysis: human-readable explanation
    """
    if not closing_ranks_by_year:
        return None

    # Group by year, take latest round (most conservative)
    year_data = {}
    for row in closing_ranks_by_year:
        yr = row["year"]
        cr = row["closing_rank"] if not is_score else row["closing_score"]
        if cr is None:
            continue
        if yr not in year_data or row["round_no"] > year_data[yr]["round_no"]:
            year_data[yr] = {"closing": cr, "round_no": row["round_no"], "opening": row.get("opening_rank") or row.get("opening_score")}

    if not year_data:
        return None

    sorted_years = sorted(year_data.keys(), reverse=True)
    cutoffs = [year_data[y]["closing"] for y in sorted_years]
    latest_cutoff = cutoffs[0]

    # Trend analysis
    trend_pct = calculate_trend(cutoffs)
    if abs(trend_pct) < 3:
        trend = "stable"
    elif trend_pct > 0:
        trend = "tougher"  # cutoff rank going up (harder to get)
    else:
        trend = "easier"

    # Project next year cutoff based on trend
    projected_cutoff = latest_cutoff * (1 + trend_pct / 100) if trend_pct != 0 else latest_cutoff

    # How many years did student qualify?
    years_qualified = 0
    for c in cutoffs:
        if is_score:
            if student_rank >= c:
                years_qualified += 1
        else:
            if student_rank <= c:
                years_qualified += 1

    total_years = len(cutoffs)
    qualification_rate = years_qualified / total_years if total_years > 0 else 0

    # Ratio of student rank to cutoff
    if is_score:
        ratio = student_rank / latest_cutoff if latest_cutoff > 0 else 0
        diff = student_rank - latest_cutoff
    else:
        ratio = student_rank / latest_cutoff if latest_cutoff > 0 else float("inf")
        diff = latest_cutoff - student_rank  # positive = buffer, negative = short

    # BASE PROBABILITY CALCULATION
    # Combine ratio + historical qualification rate + trend
    if is_score:
        # Score-based (NEET)
        if ratio >= 1.04:      base_prob = 92
        elif ratio >= 1.02:    base_prob = 82
        elif ratio >= 1.0:     base_prob = 68
        elif ratio >= 0.97:    base_prob = 50
        elif ratio >= 0.94:    base_prob = 30
        elif ratio >= 0.91:    base_prob = 14
        else:                  base_prob = 0
    else:
        # Rank-based
        if ratio <= 0.75:      base_prob = 94
        elif ratio <= 0.82:    base_prob = 88
        elif ratio <= 0.88:    base_prob = 78
        elif ratio <= 0.94:    base_prob = 65
        elif ratio <= 1.0:     base_prob = 50
        elif ratio <= 1.06:    base_prob = 34
        elif ratio <= 1.12:    base_prob = 20
        elif ratio <= 1.18:    base_prob = 10
        else:                  base_prob = 0

    if base_prob == 0:
        return None

    # ADJUSTMENTS
    # Historical qualification rate boosts/reduces probability
    hist_adjustment = (qualification_rate - 0.6) * 15  # ±15 based on history

    # Trend adjustment — if getting tougher, reduce probability slightly
    trend_adjustment = 0
    if trend == "tougher":
        trend_adjustment = -5
    elif trend == "easier":
        trend_adjustment = +4

    # Data confidence — more years of data = more confident
    confidence_factor = min(1.0, total_years / 5)

    final_prob = int(base_prob + hist_adjustment * confidence_factor + trend_adjustment)
    final_prob = max(5, min(95, final_prob))

    # Determine chance bucket
    if final_prob >= 72:
        chance = "safe"
    elif final_prob >= 38:
        chance = "moderate"
    else:
        chance = "reach"

    # Confidence rating
    if total_years >= 4:
        confidence = "high"
    elif total_years >= 2:
        confidence = "medium"
    else:
        confidence = "low"

    # Human-readable analysis
    if chance == "safe":
        analysis = f"Your rank qualifies in {years_qualified} out of {total_years} recent years. Strong chance of getting this college-branch."
    elif chance == "moderate":
        analysis = f"Your rank is near the cutoff. Qualified in {years_qualified}/{total_years} recent years. Try Round 1 — secure seat in safe colleges first."
    else:
        analysis = f"Your rank is slightly above the cutoff. Qualified in {years_qualified}/{total_years} recent years. May get through in Round 2 or 3 if seats remain."

    return {
        "chance": chance,
        "probability": final_prob,
        "confidence": confidence,
        "trend": trend,
        "trend_pct": round(trend_pct, 1),
        "latest_cutoff": latest_cutoff,
        "projected_cutoff": round(projected_cutoff),
        "diff": round(diff),
        "years_data": total_years,
        "years_qualified": years_qualified,
        "qualification_rate": round(qualification_rate * 100),
        "analysis": analysis,
        "yearwise": [
            {
                "year": y,
                "round1": next((r for r in closing_ranks_by_year if r["year"]==y and r["round_no"]==1), {}).get("closing_rank") or next((r for r in closing_ranks_by_year if r["year"]==y and r["round_no"]==1), {}).get("closing_score"),
                "round2": next((r for r in closing_ranks_by_year if r["year"]==y and r["round_no"]==2), {}).get("closing_rank") or next((r for r in closing_ranks_by_year if r["year"]==y and r["round_no"]==2), {}).get("closing_score"),
                "round3": next((r for r in closing_ranks_by_year if r["year"]==y and r["round_no"]==3), {}).get("closing_rank") or next((r for r in closing_ranks_by_year if r["year"]==y and r["round_no"]==3), {}).get("closing_score"),
            }
            for y in sorted_years
        ],
    }


def run_prediction(
    db: Session,
    exam_id: str,
    student_rank: float,
    category: str,
    branches: list[str],
    college_type: Optional[str] = None,
    home_state: Optional[str] = None,
    is_score: bool = False,
) -> list[dict]:
    """
    Main prediction function.
    Queries all colleges for given exam, runs prediction for each college×branch.
    Returns sorted list of results.
    """

    # Get all colleges for this exam with their branches
    query = text("""
        SELECT 
            c.id, c.name, c.short_name, c.location, c.city, c.state,
            c.college_type, c.naac_grade, c.annual_fee,
            c.state_rank, c.india_rank, c.established,
            c.affiliation, c.placements, c.has_hostel,
            cb.branch, cb.branch_full, cb.total_seats, cb.id as cb_id
        FROM colleges c
        JOIN college_branches cb ON cb.college_id = c.id
        JOIN college_exams ce ON ce.college_id = c.id
        WHERE ce.exam_id = :exam_id
          AND cb.exam_id = :exam_id
          AND cb.branch = ANY(:branches)
          AND c.is_active = true
          AND cb.is_active = true
          AND (:college_type IS NULL OR :college_type = 'all' OR c.college_type = :college_type)
        ORDER BY c.state_rank ASC NULLS LAST, c.india_rank ASC NULLS LAST
    """)

    colleges_branches = db.execute(query, {
        "exam_id": exam_id,
        "branches": branches,
        "college_type": college_type if college_type and college_type != "all" else None,
    }).fetchall()

    results = []

    for row in colleges_branches:
        row = dict(row._mapping)
        college_id = row["id"]
        branch = row["branch"]

        # Try primary category first, then fallbacks
        categories_to_try = [category] + get_category_fallback(category)
        pred = None
        used_category = category

        for cat in categories_to_try:
            cutoff_data = get_closing_ranks(db, college_id, exam_id, branch, cat)
            if cutoff_data:
                pred = predict_probability(student_rank, cutoff_data, is_score)
                used_category = cat
                break

        if pred is None:
            continue

        results.append({
            "college_id": college_id,
            "college_name": row["name"],
            "short_name": row["short_name"],
            "location": row["location"],
            "city": row["city"],
            "state": row["state"],
            "type": row["college_type"],
            "naac": row["naac_grade"],
            "fee": row["annual_fee"],
            "state_rank": row["state_rank"],
            "india_rank": row["india_rank"],
            "established": row["established"],
            "affiliation": row["affiliation"],
            "placements": row["placements"],
            "hostel": row["has_hostel"],
            "branch": branch,
            "branch_full": row["branch_full"],
            "seats": row["total_seats"],
            "category_used": used_category,
            "category_note": f"Data for {used_category}" if used_category != category else None,
            **pred,
        })

    # Sort: safe first → moderate → reach, then by probability desc
    chance_order = {"safe": 0, "moderate": 1, "reach": 2}
    results.sort(key=lambda x: (chance_order[x["chance"]], -x["probability"]))

    return results
