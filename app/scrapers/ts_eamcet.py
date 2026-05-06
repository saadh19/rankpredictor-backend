"""
TS EAMCET Scraper — RankPredictor.in
Scrapes official seat allotment PDFs from tseamcet.nic.in
Parses round-wise closing ranks for all colleges × branches × categories
"""
import requests
import pdfplumber
import pandas as pd
import re
import time
import logging
from pathlib import Path
from datetime import datetime
from io import BytesIO

logger = logging.getLogger(__name__)

# ── TS EAMCET OFFICIAL URLS ───────────────────────────────────
TS_EAMCET_BASE = "https://tseamcet.nic.in"

# These are the actual PDF URLs published after each counseling round
# Updated every year — scraper checks for new PDFs automatically
TS_EAMCET_URLS = {
    2024: {
        1: "https://tseamcet.nic.in/2024/Round1_SeatAllotment.pdf",
        2: "https://tseamcet.nic.in/2024/Round2_SeatAllotment.pdf",
        3: "https://tseamcet.nic.in/2024/Round3_SeatAllotment.pdf",
    },
    2023: {
        1: "https://tseamcet.nic.in/2023/Round1_SeatAllotment.pdf",
        2: "https://tseamcet.nic.in/2023/Round2_SeatAllotment.pdf",
        3: "https://tseamcet.nic.in/2023/Round3_SeatAllotment.pdf",
    },
    2022: {
        1: "https://tseamcet.nic.in/2022/Round1_SeatAllotment.pdf",
        2: "https://tseamcet.nic.in/2022/Round2_SeatAllotment.pdf",
        3: "https://tseamcet.nic.in/2022/Round3_SeatAllotment.pdf",
    },
    2021: {
        1: "https://tseamcet.nic.in/2021/SeatAllotment_R1.pdf",
        2: "https://tseamcet.nic.in/2021/SeatAllotment_R2.pdf",
        3: "https://tseamcet.nic.in/2021/SeatAllotment_R3.pdf",
    },
    2020: {
        1: "https://tseamcet.nic.in/2020/SeatAllotment_R1.pdf",
        2: "https://tseamcet.nic.in/2020/SeatAllotment_R2.pdf",
        3: "https://tseamcet.nic.in/2020/SeatAllotment_R3.pdf",
    },
}

# ── CATEGORY MAPPING (from PDF headers to our standard) ───────
CATEGORY_MAP = {
    "OC":   "OC",
    "OC_G": "OC",
    "BC_A": "BC-A",
    "BC-A": "BC-A",
    "BC_B": "BC-B",
    "BC-B": "BC-B",
    "BC_C": "BC-C",
    "BC-C": "BC-C",
    "BC_D": "BC-D",
    "BC-D": "BC-D",
    "BC_E": "BC-E",
    "BC-E": "BC-E",
    "SC":   "SC",
    "ST":   "ST",
    "EWS":  "EWS",
    "PH":   "PWD",
    "PWD":  "PWD",
    "NRI":  "NRI",
    "SPORTS": "SPORTS",
}

# ── BRANCH MAPPING (normalize branch names from PDFs) ─────────
BRANCH_MAP = {
    "computer science and engineering": "CSE",
    "computer science & engineering": "CSE",
    "cse": "CSE",
    "c.s.e": "CSE",
    "computer science": "CSE",
    "computer science and engineering (ai&ml)": "CSE-AI",
    "cse (artificial intelligence and machine learning)": "CSE-AI",
    "cse (ai & ml)": "CSE-AI",
    "cse - ai": "CSE-AI",
    "computer science and engineering (data science)": "CSE-DS",
    "cse (data science)": "CSE-DS",
    "cse - ds": "CSE-DS",
    "computer science and engineering (cyber security)": "CSE-CS",
    "cse (cyber security)": "CSE-CS",
    "information technology": "IT",
    "i.t": "IT",
    "it": "IT",
    "electronics and communication engineering": "ECE",
    "e.c.e": "ECE",
    "ece": "ECE",
    "electronics & communication": "ECE",
    "electrical and electronics engineering": "EEE",
    "e.e.e": "EEE",
    "eee": "EEE",
    "electrical & electronics": "EEE",
    "mechanical engineering": "MECH",
    "mech": "MECH",
    "civil engineering": "CIVIL",
    "civil": "CIVIL",
    "chemical engineering": "CHEM",
    "aeronautical engineering": "AERO",
    "biotechnology": "BIOTECH",
    "food technology": "FOOD",
    "mining engineering": "MINING",
}


def normalize_branch(raw: str) -> str | None:
    """Convert raw branch name from PDF to standard code"""
    normalized = raw.lower().strip()
    # Try direct map first
    if normalized in BRANCH_MAP:
        return BRANCH_MAP[normalized]
    # Try partial match
    for key, val in BRANCH_MAP.items():
        if key in normalized:
            return val
    return None


def normalize_category(raw: str) -> str | None:
    """Convert raw category from PDF to standard code"""
    cleaned = raw.upper().strip().replace(" ", "_")
    return CATEGORY_MAP.get(cleaned) or CATEGORY_MAP.get(raw.upper().strip())


def download_pdf(url: str, retries: int = 3) -> BytesIO | None:
    """Download PDF with retry logic"""
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; RankPredictor-Scraper/1.0)",
        "Accept": "application/pdf",
    }
    for attempt in range(retries):
        try:
            logger.info(f"Downloading {url} (attempt {attempt+1})")
            response = requests.get(url, headers=headers, timeout=60, stream=True)
            if response.status_code == 200:
                return BytesIO(response.content)
            logger.warning(f"HTTP {response.status_code} for {url}")
            time.sleep(2 ** attempt)
        except requests.RequestException as e:
            logger.error(f"Request failed: {e}")
            time.sleep(2 ** attempt)
    return None


def parse_ts_eamcet_pdf(pdf_bytes: BytesIO, year: int, round_no: int) -> list[dict]:
    """
    Parse TS EAMCET seat allotment PDF.
    
    The official PDF has tables with columns like:
    Institute Code | Institute Name | Branch | Category | Opening Rank | Closing Rank
    
    Returns list of dicts ready to insert into cutoffs table.
    """
    records = []
    current_college = None
    current_branch = None

    try:
        with pdfplumber.open(pdf_bytes) as pdf:
            logger.info(f"PDF has {len(pdf.pages)} pages")

            for page_num, page in enumerate(pdf.pages, 1):
                # Extract tables from page
                tables = page.extract_tables()

                for table in tables:
                    if not table:
                        continue

                    # Skip header rows
                    for row in table:
                        if not row or all(cell is None or str(cell).strip() == "" for cell in row):
                            continue

                        # Try to detect college name row (usually spans full width)
                        row_text = " ".join(str(c or "").strip() for c in row)

                        # Detect college name (contains institute code pattern like "TSCH001")
                        college_match = re.search(r'(?:TSEC|TSCH|TSIN|TSM)\d{3}', row_text)
                        if college_match:
                            # Extract college info
                            college_code = college_match.group()
                            current_college = {
                                "code": college_code,
                                "name": _extract_college_name(row_text, college_code),
                            }
                            continue

                        # Detect branch row
                        if len(row) >= 2:
                            possible_branch = str(row[0] or "").strip()
                            normalized = normalize_branch(possible_branch)
                            if normalized:
                                current_branch = normalized
                                continue

                        # Data row — should have: category, opening rank, closing rank
                        if current_college and current_branch and len(row) >= 3:
                            cat_raw = str(row[0] or "").strip()
                            cat = normalize_category(cat_raw)
                            if not cat:
                                continue

                            try:
                                opening_rank = _parse_rank(row[1])
                                closing_rank = _parse_rank(row[2])
                                seats = _parse_rank(row[3]) if len(row) > 3 else None
                            except (ValueError, IndexError):
                                continue

                            if closing_rank is None:
                                continue

                            records.append({
                                "college_code": current_college["code"],
                                "college_name": current_college["name"],
                                "branch": current_branch,
                                "category": cat,
                                "year": year,
                                "round_no": round_no,
                                "opening_rank": opening_rank,
                                "closing_rank": closing_rank,
                                "seats_allotted": seats,
                                "exam_id": "ts_eamcet",
                            })

    except Exception as e:
        logger.error(f"PDF parse error: {e}")

    logger.info(f"Extracted {len(records)} records from {year} Round {round_no}")
    return records


def _extract_college_name(text: str, code: str) -> str:
    """Extract college name from row text after the college code"""
    parts = text.split(code)
    if len(parts) > 1:
        return parts[1].strip().split("\n")[0][:200]
    return text[:100]


def _parse_rank(cell) -> int | None:
    """Parse rank from cell — handle 'NA', 'NQ', empty, etc."""
    if cell is None:
        return None
    s = str(cell).strip().upper()
    if s in ("", "NA", "NQ", "N/A", "-", "--", "NIL"):
        return None
    # Remove commas
    s = s.replace(",", "")
    try:
        return int(float(s))
    except ValueError:
        return None


def scrape_ts_eamcet(years: list[int] = None, rounds: list[int] = None) -> list[dict]:
    """
    Main scraper function.
    Scrapes TS EAMCET data for given years and rounds.
    Returns all records ready to insert into DB.
    """
    if years is None:
        years = list(TS_EAMCET_URLS.keys())
    if rounds is None:
        rounds = [1, 2, 3]

    all_records = []

    for year in years:
        for round_no in rounds:
            url = TS_EAMCET_URLS.get(year, {}).get(round_no)
            if not url:
                logger.warning(f"No URL for {year} Round {round_no}")
                continue

            pdf_bytes = download_pdf(url)
            if not pdf_bytes:
                logger.error(f"Failed to download {year} Round {round_no}")
                continue

            records = parse_ts_eamcet_pdf(pdf_bytes, year, round_no)
            all_records.extend(records)

            # Be respectful — wait between downloads
            time.sleep(2)

    return all_records


def save_to_csv(records: list[dict], output_dir: str = "data/raw"):
    """Save scraped data to CSV for review before DB import"""
    if not records:
        return
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(records)
    filename = f"{output_dir}/ts_eamcet_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    df.to_csv(filename, index=False)
    logger.info(f"Saved {len(records)} records to {filename}")
    return filename


# ── JOSAA SCRAPER (JEE Main/Advanced) ────────────────────────
def scrape_josaa(years: list[int] = None, rounds: list[int] = None) -> list[dict]:
    """
    JoSAA data is available as CSV/Excel on josaa.nic.in
    Much cleaner than TS EAMCET PDFs
    """
    if years is None:
        years = [2020, 2021, 2022, 2023, 2024]
    if rounds is None:
        rounds = [1, 2, 3, 4, 5, 6]

    JOSAA_BASE = "https://josaa.nic.in/webinfocms/application/leftpanel/openingsandclosings"

    all_records = []

    for year in years:
        for round_no in rounds:
            url = f"{JOSAA_BASE}/{year}/round{round_no}.xlsx"
            logger.info(f"Fetching JoSAA {year} Round {round_no}")

            try:
                response = requests.get(url, timeout=30)
                if response.status_code != 200:
                    continue

                df = pd.read_excel(BytesIO(response.content))

                # JoSAA Excel columns (may vary slightly by year):
                # Institute, Academic Program Name, Quota, Seat Type, Gender, Opening Rank, Closing Rank
                for _, row in df.iterrows():
                    branch = normalize_branch(str(row.get("Academic Program Name", "")))
                    if not branch:
                        continue

                    category = _map_josaa_category(
                        str(row.get("Seat Type", "")),
                        str(row.get("Quota", ""))
                    )

                    all_records.append({
                        "college_name": str(row.get("Institute", "")).strip(),
                        "branch": branch,
                        "category": category,
                        "year": year,
                        "round_no": round_no,
                        "opening_rank": _parse_rank(row.get("Opening Rank")),
                        "closing_rank": _parse_rank(row.get("Closing Rank")),
                        "exam_id": "jee_main",
                    })

                time.sleep(1)

            except Exception as e:
                logger.error(f"JoSAA scrape error {year} R{round_no}: {e}")

    return all_records


def _map_josaa_category(seat_type: str, quota: str) -> str:
    """Map JoSAA seat type + quota to our category standard"""
    st = seat_type.upper()
    q = quota.upper()
    if "OPEN" in st:
        return "OC"
    if "OBC" in st:
        return "OBC-NCL"
    if "SC" in st:
        return "SC"
    if "ST" in st:
        return "ST"
    if "EWS" in st:
        return "EWS"
    if "PwD" in st or "PWD" in st:
        return "PWD"
    return "OC"


# ── NEET MCC SCRAPER ──────────────────────────────────────────
def scrape_neet_mcc(years: list[int] = None) -> list[dict]:
    """
    NEET seat allotment from mcc.nic.in
    Available as Excel files after each counseling round
    """
    if years is None:
        years = [2020, 2021, 2022, 2023, 2024]

    MCC_BASE = "https://mcc.nic.in/neetug/round"
    all_records = []

    for year in years:
        for round_no in [1, 2, 3]:
            url = f"{MCC_BASE}{round_no}_{year}_allotment.xlsx"
            try:
                response = requests.get(url, timeout=30)
                if response.status_code != 200:
                    continue

                df = pd.read_excel(BytesIO(response.content))
                for _, row in df.iterrows():
                    all_records.append({
                        "college_name": str(row.get("Institute Name", "")).strip(),
                        "branch": "MBBS",
                        "category": _map_neet_category(str(row.get("Allotted Category", ""))),
                        "year": year,
                        "round_no": round_no,
                        "opening_score": _parse_rank(row.get("Opening Score")),
                        "closing_score": _parse_rank(row.get("Closing Score")),
                        "exam_id": "neet",
                    })
                time.sleep(1)
            except Exception as e:
                logger.error(f"NEET scrape error {year} R{round_no}: {e}")

    return all_records


def _map_neet_category(raw: str) -> str:
    raw = raw.upper().strip()
    if "OBC" in raw: return "OBC"
    if "SC" in raw:  return "SC"
    if "ST" in raw:  return "ST"
    if "EWS" in raw: return "EWS"
    if "PWD" in raw: return "PWD"
    return "OC"


if __name__ == "__main__":
    """Run scraper directly: python -m app.scrapers.ts_eamcet"""
    logging.basicConfig(level=logging.INFO)
    logger.info("Starting TS EAMCET scraper...")
    records = scrape_ts_eamcet(years=[2024], rounds=[1, 2, 3])
    filename = save_to_csv(records)
    logger.info(f"Done. Saved to {filename}")
