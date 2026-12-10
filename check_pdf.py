#!/usr/bin/env python3
"""
Reusable PDF Existence & Duplicate Checker for @sciqbbot
Checks a local or uploaded PDF against notes.db and user_contributions/contributions.json using:
1. Telegram file_unique_id (for re-forwarded Telegram files)
2. Normalized filename match
3. Exact file size match (> 50 KB)
4. SHA-256 content hash (for exact byte copies even if renamed)
5. Deep PDF Page-1 inspection (Course Code + Semester + Exam Type + Session) via pypdf
"""

import re
import sys
import json
import hashlib
import sqlite3
from pathlib import Path

try:
    import pypdf
except ImportError:
    pypdf = None

BASE_DIR = Path(__file__).resolve().parent
DB_FILE = BASE_DIR / "notes.db"
CONTRIB_LOG = BASE_DIR / "user_contributions" / "contributions.json"

COURSE_CODE_RE = re.compile(r"\b([A-Z]{3,6})[- ]?(\d{2,4}[A-Z]?)\b")
SESSION_RE = re.compile(r"\b(20\d{2}[-–]\d{2,4})\b")


def extract_pdf_signature(pdf_path: Path):
    """Extract course codes, exam type, session, and page count from first 2 pages."""
    if pypdf is None or not pdf_path.exists() or pdf_path.suffix.lower() != ".pdf":
        return {}
    try:
        reader = pypdf.PdfReader(str(pdf_path))
        text = ""
        for page in reader.pages[:2]:
            text += (page.extract_text() or "") + "\n"
        norm_text = re.sub(r"\s+", " ", text).strip()
        codes = []
        for prefix, num in COURSE_CODE_RE.findall(norm_text.upper()):
            if prefix in {"PAGE", "PART", "UNIT", "SEM", "REF", "MAX", "TIME", "NEP", "FULL", "ROLL"}:
                continue
            codes.append(f"{prefix}{num}")
        sessions = SESSION_RE.findall(norm_text)
        t_low = norm_text.lower()
        exam_type = None
        if "mid term" in t_low or "mid-term" in t_low or "midterm" in t_low:
            exam_type = "midterm"
        elif "end term" in t_low or "end-term" in t_low or "endterm" in t_low or "end semester" in t_low:
            exam_type = "endterm"
        return {
            "pages": len(reader.pages),
            "codes": list(dict.fromkeys(codes)),
            "sessions": [s.replace("–", "-") for s in sessions],
            "exam_type": exam_type,
            "snippet": norm_text[:300],
        }
    except Exception:
        return {}


def compute_sha256(file_path: Path) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def check_metadata_exists(file_unique_id: str = "", orig_name: str = "", file_size: int = 0):
    """Fast check before downloading using file_unique_id, filename, or exact file_size."""
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("""
        SELECT n.id, n.title, n.semester, n.file_size, n.channel_message_id, s.name as subj_name
        FROM notes n
        JOIN subjects s ON n.subject_id = s.id
    """).fetchall()
    conn.close()

    orig_low = (orig_name or "").strip().lower()
    for r in rows:
        if orig_low and r["title"].strip().lower() == orig_low:
            return ("db", "Exact filename match", dict(r))
        if file_size and file_size > 50_000 and r["file_size"] == file_size:
            return ("db", "Exact file size match", dict(r))

    if CONTRIB_LOG.exists():
        try:
            items = json.loads(CONTRIB_LOG.read_text(encoding="utf-8"))
            for item in items:
                if file_unique_id and item.get("file_unique_id") == file_unique_id:
                    return ("contrib", "Same Telegram file already submitted", item)
                prev_orig = (item.get("orig_name") or "").strip().lower()
                if orig_low and prev_orig == orig_low and (not file_size or item.get("file_size") == file_size):
                    return ("contrib", "Same filename already submitted", item)
        except Exception:
            pass

    return (None, None, None)


def check_pdf_exists(file_path: Path, orig_name: str = "", file_size: int = 0, file_unique_id: str = ""):
    """Full check including metadata + SHA-256 hash + PDF Page-1 Course Code/Session/ExamType."""
    actual_size = file_size or (file_path.stat().st_size if file_path.exists() else 0)
    actual_name = orig_name or file_path.name

    src, reason, info = check_metadata_exists(file_unique_id, actual_name, actual_size)
    if src:
        return (src, reason, info, {})

    sha = compute_sha256(file_path) if file_path.exists() else ""

    # Check SHA-256 against contributions.json
    if sha and CONTRIB_LOG.exists():
        try:
            items = json.loads(CONTRIB_LOG.read_text(encoding="utf-8"))
            for item in items:
                if item.get("sha256") == sha:
                    return ("contrib", "Exact file content (SHA-256) already submitted", item, {"sha256": sha})
        except Exception:
            pass

    # Deep PDF text check (Course Code + Session + Exam Type)
    sig = extract_pdf_signature(file_path)
    if sha:
        sig["sha256"] = sha

    codes = sig.get("codes") or []
    if codes:
        conn = sqlite3.connect(DB_FILE)
        conn.row_factory = sqlite3.Row
        rows = conn.execute("""
            SELECT n.id, n.title, n.semester, n.file_size, n.channel_message_id, s.name as subj_name
            FROM notes n
            JOIN subjects s ON n.subject_id = s.id
        """).fetchall()
        conn.close()

        for r in rows:
            t_low = r["title"].lower()
            db_codes = {f"{p}{n}" for p, n in COURSE_CODE_RE.findall(r["title"].upper())}
            for code in codes:
                if code in db_codes:
                    # Check session compatibility (2025-26 vs 2026-27)
                    sessions = sig.get("sessions") or []
                    session_ok = True
                    if sessions:
                        # Look for a session pattern in the DB title
                        db_sessions = SESSION_RE.findall(r["title"])
                        if db_sessions and not any(s[:7] in db_s or db_s in s for s in sessions for db_s in db_sessions):
                            session_ok = False

                    # Check exam type compatibility (MidTerm vs EndTerm)
                    exam_ok = True
                    ex = sig.get("exam_type")
                    if ex == "midterm" and ("endterm" in t_low or "end term" in t_low or "end_term" in t_low):
                        exam_ok = False
                    elif ex == "endterm" and ("midterm" in t_low or "mid term" in t_low or "mid_term" in t_low):
                        exam_ok = False

                    if session_ok and exam_ok:
                        return ("db", f"Matched course code {code} in PDF text", dict(r), sig)

    return (None, None, None, sig)


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 check_pdf.py <file_or_folder>")
        sys.exit(1)

    target = Path(sys.argv[1])
    targets = sorted(target.rglob("*")) if target.is_dir() else [target]
    files = [p for p in targets if p.is_file() and not p.name.startswith(".")]

    for p in files:
        src, reason, info, sig = check_pdf_exists(p)
        if src == "db":
            print(f"❌ EXISTS IN BOT [{reason}]: {p.name}")
            print(f"   -> {info['title']} | {info['subj_name']} (Sem {info['semester']}) [msg={info['channel_message_id']}]")
        elif src == "contrib":
            print(f"⏳ ALREADY SUBMITTED [{reason}]: {p.name}")
        else:
            codes_str = f" | Codes: {sig.get('codes')}" if sig.get("codes") else ""
            print(f"✅ NEW (Not in bot yet): {p.name}{codes_str}")


if __name__ == "__main__":
    main()
