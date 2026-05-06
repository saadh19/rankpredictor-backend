"""
Database Models — RankPredictor.in
SQLAlchemy ORM models for PostgreSQL (Supabase)
"""
from sqlalchemy import (
    Column, Integer, String, Float, Boolean,
    DateTime, ForeignKey, Text, JSON, Index
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from datetime import datetime

Base = declarative_base()


# ── EXAM ─────────────────────────────────────────────────────
class Exam(Base):
    __tablename__ = "exams"

    id         = Column(String(30), primary_key=True)   # "ts_eamcet"
    name       = Column(String(100), nullable=False)     # "TS EAMCET"
    full_name  = Column(String(200))
    body       = Column(String(100))                     # "TSCHE"
    exam_type  = Column(String(20))                      # "rank" | "score" | "percentile"
    max_value  = Column(Integer)                         # max rank or max score
    state      = Column(String(10))                      # "TS" | "national"
    is_active  = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    colleges   = relationship("CollegeExam", back_populates="exam")


# ── COLLEGE ───────────────────────────────────────────────────
class College(Base):
    __tablename__ = "colleges"

    id            = Column(String(50), primary_key=True)  # "ou_hyd"
    name          = Column(String(300), nullable=False)
    short_name    = Column(String(50))
    location      = Column(String(200))
    city          = Column(String(100))
    state         = Column(String(10))
    college_type  = Column(String(20))   # "govt" | "aided" | "private" | "deemed"
    naac_grade    = Column(String(10))   # "A++"
    annual_fee    = Column(Integer)      # in rupees
    state_rank    = Column(Integer)      # TS engineering rank
    india_rank    = Column(Integer)      # NIRF rank
    established   = Column(Integer)      # year
    affiliation   = Column(String(200))
    website       = Column(String(300))
    placements    = Column(String(100))  # "₹4-22 LPA"
    has_hostel    = Column(Boolean, default=False)
    address       = Column(Text)
    phone         = Column(String(50))
    email         = Column(String(100))
    is_active     = Column(Boolean, default=True)
    created_at    = Column(DateTime, default=datetime.utcnow)
    updated_at    = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    branches      = relationship("CollegeBranch", back_populates="college")
    exams         = relationship("CollegeExam", back_populates="college")

    __table_args__ = (
        Index("idx_college_state", "state"),
        Index("idx_college_type", "college_type"),
        Index("idx_college_state_rank", "state_rank"),
        Index("idx_college_india_rank", "india_rank"),
    )


# ── COLLEGE-EXAM MAPPING ──────────────────────────────────────
class CollegeExam(Base):
    __tablename__ = "college_exams"

    id         = Column(Integer, primary_key=True, autoincrement=True)
    college_id = Column(String(50), ForeignKey("colleges.id"), nullable=False)
    exam_id    = Column(String(30), ForeignKey("exams.id"), nullable=False)

    college    = relationship("College", back_populates="exams")
    exam       = relationship("Exam", back_populates="colleges")


# ── BRANCH ───────────────────────────────────────────────────
class CollegeBranch(Base):
    __tablename__ = "college_branches"

    id         = Column(Integer, primary_key=True, autoincrement=True)
    college_id = Column(String(50), ForeignKey("colleges.id"), nullable=False)
    exam_id    = Column(String(30), nullable=False)
    branch     = Column(String(30), nullable=False)   # "CSE"
    branch_full= Column(String(200))                  # "Computer Science & Engineering"
    total_seats= Column(Integer)
    is_active  = Column(Boolean, default=True)

    college    = relationship("College", back_populates="branches")
    cutoffs    = relationship("Cutoff", back_populates="branch_rel")

    __table_args__ = (
        Index("idx_branch_college", "college_id"),
        Index("idx_branch_exam", "exam_id"),
        Index("idx_branch_name", "branch"),
    )


# ── CUTOFF ────────────────────────────────────────────────────
class Cutoff(Base):
    """
    One row = one college × branch × category × year × round
    This is the CORE table — 50+ million rows in production
    """
    __tablename__ = "cutoffs"

    id              = Column(Integer, primary_key=True, autoincrement=True)
    college_branch_id = Column(Integer, ForeignKey("college_branches.id"), nullable=False)
    college_id      = Column(String(50), nullable=False)  # denormalized for fast queries
    exam_id         = Column(String(30), nullable=False)
    branch          = Column(String(30), nullable=False)
    category        = Column(String(20), nullable=False)   # "BC-E"
    year            = Column(Integer, nullable=False)       # 2024
    round_no        = Column(Integer, nullable=False)       # 1 | 2 | 3
    opening_rank    = Column(Integer)
    closing_rank    = Column(Integer)
    opening_score   = Column(Float)   # for NEET/score-based
    closing_score   = Column(Float)
    seats_allotted  = Column(Integer)
    source_url      = Column(String(500))  # official govt URL
    verified        = Column(Boolean, default=False)
    created_at      = Column(DateTime, default=datetime.utcnow)

    branch_rel      = relationship("CollegeBranch", back_populates="cutoffs")

    __table_args__ = (
        Index("idx_cutoff_lookup", "college_id", "exam_id", "branch", "category", "year"),
        Index("idx_cutoff_exam_year", "exam_id", "year"),
        Index("idx_cutoff_category", "category"),
        Index("idx_cutoff_rank", "closing_rank"),
    )


# ── ANALYTICS ────────────────────────────────────────────────
class SearchLog(Base):
    """Every search a student makes — for analytics dashboard"""
    __tablename__ = "search_logs"

    id           = Column(Integer, primary_key=True, autoincrement=True)
    session_id   = Column(String(100))
    exam_id      = Column(String(30))
    rank_or_score= Column(Float)
    category     = Column(String(20))
    branches     = Column(JSON)           # ["CSE", "ECE"]
    college_type = Column(String(20))
    home_state   = Column(String(10))
    result_count = Column(Integer)
    safe_count   = Column(Integer)
    moderate_count = Column(Integer)
    reach_count  = Column(Integer)
    ip_address   = Column(String(50))
    user_agent   = Column(String(500))
    city         = Column(String(100))    # from IP geolocation
    state        = Column(String(10))
    device_type  = Column(String(20))     # mobile | desktop | tablet
    created_at   = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        Index("idx_search_exam", "exam_id"),
        Index("idx_search_date", "created_at"),
        Index("idx_search_category", "category"),
        Index("idx_search_city", "city"),
    )


class CollegeView(Base):
    """Track which colleges students expand/view for analytics"""
    __tablename__ = "college_views"

    id          = Column(Integer, primary_key=True, autoincrement=True)
    college_id  = Column(String(50))
    branch      = Column(String(30))
    session_id  = Column(String(100))
    created_at  = Column(DateTime, default=datetime.utcnow)


class DownloadLog(Base):
    """Track downloads"""
    __tablename__ = "download_logs"

    id           = Column(Integer, primary_key=True, autoincrement=True)
    format       = Column(String(10))   # csv | excel | pdf
    exam_id      = Column(String(30))
    result_count = Column(Integer)
    session_id   = Column(String(100))
    created_at   = Column(DateTime, default=datetime.utcnow)


class AIQueryLog(Base):
    """Track AI counselor usage"""
    __tablename__ = "ai_query_logs"

    id          = Column(Integer, primary_key=True, autoincrement=True)
    question    = Column(Text)
    exam_id     = Column(String(30))
    category    = Column(String(20))
    session_id  = Column(String(100))
    tokens_used = Column(Integer)
    created_at  = Column(DateTime, default=datetime.utcnow)


# ── SCRAPER LOG ───────────────────────────────────────────────
class ScraperRun(Base):
    """Track scraper runs for admin monitoring"""
    __tablename__ = "scraper_runs"

    id            = Column(Integer, primary_key=True, autoincrement=True)
    exam_id       = Column(String(30))
    year          = Column(Integer)
    round_no      = Column(Integer)
    status        = Column(String(20))   # running | done | failed
    records_added = Column(Integer, default=0)
    errors        = Column(Integer, default=0)
    source_url    = Column(String(500))
    notes         = Column(Text)
    started_at    = Column(DateTime, default=datetime.utcnow)
    finished_at   = Column(DateTime)
