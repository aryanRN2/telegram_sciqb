#!/usr/bin/env python3
"""
Official BHU Faculty & Department Database Builder
Configures all official faculties and departments provided by user:
1. Optional & Additional (NEP Courses: AEC, VAC, SEC, MD) - Placed at the very top!
2. Faculty of Science
3. Faculty of Social Sciences
4. Faculty of Arts
5. Faculty of Commerce
6. Faculty of Performing Arts
7. Faculty of Visual Arts
8. Faculty of Sanskrit Vidya Dharma Vigyan
9. Faculty of Environment & Sustainable Development
10. Faculty of Dental Sciences
11. Mahila Maha Vidyalaya (MMV)
"""



import os
import re
import json
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_FILE = BASE_DIR / "notes.db"
HISTORY_FILE = BASE_DIR / "bot_history.json"

# All official BHU faculties with emojis - Optional & Additional at the TOP (#1)
BHU_FACULTIES = [
    (1, "Optional & Additional (NEP)", "✨", "Select an Optional & Additional course category below to browse PYQs:"),
    (2, "Faculty of Science", "🔬", "Physics, Chemistry, Maths, Geology, Botany, Zoology..."),
    (3, "Faculty of Social Sciences", "🏛️", "Economics, History, Political Science, Sociology, Psychology..."),
    (4, "Faculty of Arts", "📚", "AIHC, English, Hindi, Sanskrit, Philosophy, Languages..."),
    (5, "Faculty of Commerce", "📊", "Commerce, Accounting, Business, Banking, Law..."),
    (6, "Faculty of Performing Arts", "🎭", "Vocal Music, Instrumental, Dance, Musicology..."),
    (7, "Faculty of Visual Arts", "🎨", "Painting, Applied Arts, Textile Design, Ceramics..."),
    (8, "Faculty of Sanskrit Vidya Dharma Vigyan", "🕉️", "Veda, Vyakarana, Sahitya, Jyotish, Darshan..."),
    (9, "Faculty of Environment & Sustainable Development", "🌱", "Environment, Remote Sensing, Sustainability..."),
    (10, "Faculty of Dental Sciences", "🩺", "Dentistry, Oral Health, Medical Sciences..."),
    (11, "Mahila Maha Vidyalaya", "🏫", "Home Science, Clinical Nutrition, MMV Courses..."),
]

# Exact official departments per faculty
BHU_DEPARTMENTS = {
    "Optional & Additional (NEP)": [
        ("Ability Enhancement (AEC)", "💡"),
        ("Value Added Courses (VAC)", "🏅"),
        ("Skill Enhancement (SEC)", "🛠️"),
        ("Multidisciplinary (MD)", "🧩"),
    ],
    "Faculty of Science": [
        ("Mathematics", "📐"),
        ("Physics", "⚛️"),
        ("Chemistry", "🧪"),
        ("Geography", "🌍"),
        ("Geology", "⛰️"),
        ("Geophysics", "🧲"),
        ("Statistics", "📊"),
        ("Computer Science", "💻"),
        ("Botany", "🌿"),
        ("Zoology", "🐾"),
        ("Biochemistry", "🧬"),
        ("Molecular And Human Genetics", "🔬"),
        ("School of Bio-Technology", "🧫"),
        ("Centre for Genetic Disorder", "🩺"),
        ("DST-CIMS", "📈"),
    ],
    "Faculty of Social Sciences": [
        ("Economics", "📈"),
        ("History", "📜"),
        ("Political Science", "⚖️"),
        ("Sociology", "👥"),
        ("Psychology", "🧠"),
        ("Centre for Women's Studies and Development", "👩"),
        ("Centre for the Study of Social Inclusion", "🤝"),
        ("Malaviya Centre for Peace Research", "🕊️"),
    ],
    "Faculty of Arts": [
        ("A.I.H.C. & Archaeology", "🏺"),
        ("English", "📖"),
        ("Hindi", "✍️"),
        ("Sanskrit", "🕉️"),
        ("Philosophy & Religion", "🧘"),
        ("Linguistics", "🗣️"),
        ("History of Art", "🖼️"),
        ("Bengali", "📜"),
        ("Marathi", "📜"),
        ("Telugu", "📜"),
        ("Urdu", "📜"),
        ("Arabic", "📜"),
        ("Persian", "📜"),
        ("French Studies", "🗼"),
        ("German Studies", "🏰"),
        ("Foreign Languages", "🌐"),
        ("Indian Languages", "🇮🇳"),
        ("Bharat Adhyayan Kendra", "🏛️"),
        ("Bhojpuri Adhyayan Kendra", "🌾"),
        ("CTHS", "📜"),
        ("Malaviya Moolya Anusheelan Kendra", "🙏"),
        ("Museology", "🏛️"),
        ("Pali & Buddhist Studies", "☸️"),
    ],
    "Faculty of Commerce": [
        ("Commerce", "📊"),
    ],
    "Faculty of Performing Arts": [
        ("Vocal Music", "🎤"),
        ("Instrumental Music", "🎻"),
        ("Dance", "💃"),
        ("Musicology", "🎵"),
    ],
    "Faculty of Visual Arts": [
        ("Painting", "🎨"),
        ("Applied Arts", "🖌️"),
        ("Textile Design", "🧵"),
        ("Plastic Arts", "🗿"),
        ("Pottery & Ceramics", "🏺"),
    ],
    "Faculty of Sanskrit Vidya Dharma Vigyan": [
        ("Sahitya", "📜"),
        ("Veda", "📿"),
        ("Vyakarana", "✍️"),
        ("Jyotish", "🪐"),
        ("Dharmashastra & Mimansa", "⚖️"),
        ("Dharmagam", "🕉️"),
        ("Vaidic Darshan", "🧘"),
        ("Buddha & Jain Darshan", "☸️"),
    ],
    "Faculty of Environment & Sustainable Development": [
        ("Environment and Sustainable Development", "🌱"),
    ],
    "Faculty of Dental Sciences": [
        ("Dentistry", "🦷"),
    ],
    "Mahila Maha Vidyalaya": [
        ("Home Science", "🏡"),
    ],
}


def map_bhu(path_str):
    p_low = path_str.lower()
    fname = Path(path_str).name.lower()

    # 0. Exact replica-folder mapping: bot_structure_replica/<02. Faculty>/<01. Dept>/...
    if "bot_structure_replica/" in path_str:
        rel = path_str.split("bot_structure_replica/", 1)[1]
        parts = Path(rel).parts
        if len(parts) >= 2:
            fac_clean = re.sub(r"^\d+\.\s*", "", parts[0])
            dept_clean = re.sub(r"^\d+\.\s*", "", parts[1])
            if len(parts) >= 3 and not parts[2].lower().startswith("semester"):
                sub_clean = re.sub(r"^\d+\.\s*", "", parts[2])
                if sub_clean.islower():
                    sub_clean = sub_clean.title()
                return fac_clean, f"{dept_clean} > {sub_clean}"
            return fac_clean, dept_clean

    # 0b. Direct NOTES/ folder mapping
    if "/NOTES/" in path_str:
        rel = path_str.split("/NOTES/", 1)[1]
        top = Path(rel).parts[0].lower()
        notes_map = {
            "chemistry": ("Faculty of Science", "Chemistry"),
            "cs": ("Faculty of Science", "Computer Science"),
            "phy": ("Faculty of Science", "Physics"),
            "geoglogy": ("Faculty of Science", "Geology"),
            "geology": ("Faculty of Science", "Geology"),
            "maths": ("Faculty of Science", "Mathematics"),
            "zoology": ("Faculty of Science", "Zoology"),
            "geography": ("Faculty of Science", "Geography"),
        }
        if top in notes_map:
            return notes_map[top]

    # 1. Optional / AEC / VAC / SEC / MD
    # Skip false-positive 'aech' from typo 'AECHAEOLOGY'
    if "aech" in p_low or "archaeology" in p_low:
        return "Faculty of Arts", "A.I.H.C. & Archaeology"

    # Value Added Courses (VAC) - check specific VAC codes/tags before generic 'ability'
    if any(k in fname for k in ["bhuva", "ayuva"]) or ("vac" in p_low and "ayurveda" in p_low):
        return "Optional & Additional (NEP)", "Value Added Courses (VAC) > Ayurveda"
    if any(k in fname for k in ["envva"]) or ("vac" in p_low and "environment" in p_low):
        return "Optional & Additional (NEP)", "Value Added Courses (VAC) > Environment"
    if any(k in fname for k in ["theva"]) or any(k in p_low for k in ["/vac", "vac_", "vac.", "vac ", "value add", "value addition"]):
        if any(k in fname for k in ["engae", "aec"]):
            return "Optional & Additional (NEP)", "Ability Enhancement (AEC) > English"
        return "Optional & Additional (NEP)", "Value Added Courses (VAC) > Theosophy & General"

    # Skill Enhancement (SEC) -> sub-subjects (Physics, Maths, English, Hindi, Economics, Sociology)
    if any(k in fname for k in ["physe"]) or ("sec" in p_low and "physics" in p_low):
        return "Optional & Additional (NEP)", "Skill Enhancement (SEC) > Physics"
    if any(k in fname for k in ["matse"]) or ("sec" in p_low and "math" in p_low):
        return "Optional & Additional (NEP)", "Skill Enhancement (SEC) > Mathematics"
    if any(k in fname for k in ["engse"]):
        return "Optional & Additional (NEP)", "Skill Enhancement (SEC) > English"
    if any(k in fname for k in ["hinse", "asec"]):
        return "Optional & Additional (NEP)", "Skill Enhancement (SEC) > Hindi"
    if any(k in fname for k in ["ecose"]):
        return "Optional & Additional (NEP)", "Skill Enhancement (SEC) > Economics"
    if any(k in p_low for k in ["/sec", "sec_", "sec ", "skill enhancement"]):
        if "sociology" in p_low or "sociology" in fname:
            return "Optional & Additional (NEP)", "Skill Enhancement (SEC) > Sociology"
        return "Optional & Additional (NEP)", "Skill Enhancement (SEC) > English"

    # Multidisciplinary (MD)
    if any(k in fname for k in ["cscmd"]) or any(k in p_low for k in ["multidisciplinary", "cscmd"]):
        return "Optional & Additional (NEP)", "Multidisciplinary (MD)"

    # Ability Enhancement (AEC) -> sub-categories (e.g. English)
    if any(k in fname for k in ["engae", "aec"]) or any(k in p_low for k in ["/aec", "aec_", "aec ", "ability"]):
        return "Optional & Additional (NEP)", "Ability Enhancement (AEC) > English"

    # 2. Commerce
    if any(k in p_low for k in ["commerce", "bch", "b.com", "business", "accounting", "banking", "auditing", "brf"]):
        return "Faculty of Commerce", "Commerce"

    # 3. Science
    if "faculty of science" in p_low and "mathematics" in p_low:
        return "Faculty of Science", "Mathematics"

    if any(k in p_low for k in ["1 science", "/science/"]):
        if any(k in p_low for k in ["math", "calculus", "algebra"]):
            return "Faculty of Science", "Mathematics"
        if "physics" in p_low:
            return "Faculty of Science", "Physics"
        if "chemistry" in p_low:
            return "Faculty of Science", "Chemistry"
        if "geography" in p_low:
            return "Faculty of Science", "Geography"
        if "geology" in p_low:
            return "Faculty of Science", "Geology"
        if "geophysics" in p_low:
            return "Faculty of Science", "Geophysics"
        if "statistic" in p_low:
            return "Faculty of Science", "Statistics"
        if any(k in p_low for k in ["computer", "cyber security"]):
            return "Faculty of Science", "Computer Science"
        if "botany" in p_low:
            return "Faculty of Science", "Botany"
        if "zoology" in p_low:
            return "Faculty of Science", "Zoology"
        if "home science" in p_low or "hsc" in p_low:
            return "Mahila Maha Vidyalaya", "Home Science"
        if "environmental" in p_low or "remote sensing" in p_low:
            return "Faculty of Environment & Sustainable Development", "Environment and Sustainable Development"
        return "Faculty of Science", "Physics"

    # Direct Science subject check
    if "geography" in p_low or "ggr" in p_low:
        return "Faculty of Science", "Geography"
    if any(k in p_low for k in ["computer science", "cyber security", "information technology"]):
        return "Faculty of Science", "Computer Science"
    if any(k in p_low for k in ["math", "calculus", "algebra"]):
        return "Faculty of Science", "Mathematics"
    if "physics" in p_low:
        return "Faculty of Science", "Physics"
    if "chemistry" in p_low:
        return "Faculty of Science", "Chemistry"
    if "geology" in p_low:
        return "Faculty of Science", "Geology"
    if "geophysics" in p_low:
        return "Faculty of Science", "Geophysics"
    if "botany" in p_low:
        return "Faculty of Science", "Botany"
    if "zoology" in p_low:
        return "Faculty of Science", "Zoology"
    if "home science" in p_low or "hsc" in p_low:
        return "Mahila Maha Vidyalaya", "Home Science"
    if "environmental" in p_low or "remote sensing" in p_low:
        return "Faculty of Environment & Sustainable Development", "Environment and Sustainable Development"

    # 4. Social Sciences
    if "economics" in p_low or "ecb" in p_low:
        return "Faculty of Social Sciences", "Economics"
    if "history" in p_low or "his" in p_low:
        if "aihc" in p_low or "archaeology" in p_low or "baa" in p_low:
            return "Faculty of Arts", "A.I.H.C. & Archaeology"
        return "Faculty of Social Sciences", "History"
    if "political" in p_low or "bso" in p_low or "pol" in p_low:
        return "Faculty of Social Sciences", "Political Science"
    if "psychology" in p_low or "bsp" in p_low:
        return "Faculty of Social Sciences", "Psychology"
    if "sociology" in p_low or "bss" in p_low or "soc" in p_low:
        return "Faculty of Social Sciences", "Sociology"

    # 5. Arts
    if "aihc" in p_low or "archaeology" in p_low or "baa" in p_low:
        return "Faculty of Arts", "A.I.H.C. & Archaeology"
    if "english" in p_low or "bae" in p_low:
        return "Faculty of Arts", "English"
    if "hindi" in p_low or "hin" in p_low or "bah" in p_low:
        return "Faculty of Arts", "Hindi"
    if "sanskrit" in p_low or "bak" in p_low:
        return "Faculty of Arts", "Sanskrit"
    if "philosophy" in p_low:
        return "Faculty of Arts", "Philosophy & Religion"
    if "linguistics" in p_low:
        return "Faculty of Arts", "Linguistics"
    if "bengali" in p_low:
        return "Faculty of Arts", "Bengali"
    if "urdu" in p_low:
        return "Faculty of Arts", "Urdu"
    if "arabic" in p_low:
        return "Faculty of Arts", "Arabic"
    if "marathi" in p_low:
        return "Faculty of Arts", "Marathi"
    if "telugu" in p_low:
        return "Faculty of Arts", "Telugu"
    if "french" in p_low:
        return "Faculty of Arts", "French Studies"
    if "german" in p_low:
        return "Faculty of Arts", "German Studies"

    # 6. Performing & Visual Arts
    if any(k in p_low for k in ["music", "performing", "vocal", "instrumental", "dance"]):
        return "Faculty of Performing Arts", "Vocal Music"
    if any(k in p_low for k in ["painting", "fine arts", "applied arts", "textile", "visual arts", "pan"]):
        return "Faculty of Visual Arts", "Painting"

    # 7. SVDV
    if any(k in p_low for k in ["jyotish", "dharmashastra", "veda", "vyakarana", "sahitya", "darshan", "svdv"]):
        return "Faculty of Sanskrit Vidya Dharma Vigyan", "Sahitya"

    return "Faculty of Arts", "English"


def clean_semester(path_str):
    # 1. sem 3, sem-3, semester 3, sem.iii
    match = re.search(r"(?:sem(?:ester)?|sem\.)\s*[-_]?\s*([0-9ivx]+)", path_str, re.IGNORECASE)
    if match:
        val = match.group(1).lower()
        r_map = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8}
        if val in r_map:
            return r_map[val]
        if val.isdigit() and 1 <= int(val) <= 8:
            return int(val)

    # 2. 3rd sem, 1st sem, 2nd sem, etc.
    match2 = re.search(r"([0-9ivx]+)\s*(?:st|nd|rd|th)?\s*sem", path_str, re.IGNORECASE)
    if match2:
        val = match2.group(1).lower()
        r_map = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8}
        if val in r_map:
            return r_map[val]
        if val.isdigit() and 1 <= int(val) <= 8:
            return int(val)

    if "vac ii" in path_str.lower() or "envva-21" in path_str.lower() or "/02. value added courses (vac)/environment/" in path_str.lower():
        return 2

    return 1


def build_db():
    if not HISTORY_FILE.exists():
        print(f"❌ Error: {HISTORY_FILE} not found.")
        return

    with open(HISTORY_FILE, "r", encoding="utf-8") as f:
        history = json.load(f)

    if DB_FILE.exists():
        DB_FILE.unlink()

    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()

    c.execute("""
        CREATE TABLE departments (
            id INTEGER PRIMARY KEY,
            name TEXT UNIQUE,
            emoji TEXT,
            subtitle TEXT
        )
    """)
    c.execute("""
        CREATE TABLE subjects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            department_id INTEGER,
            parent_subject_id INTEGER DEFAULT NULL,
            name TEXT,
            emoji TEXT,
            UNIQUE(department_id, parent_subject_id, name),
            FOREIGN KEY(department_id) REFERENCES departments(id),
            FOREIGN KEY(parent_subject_id) REFERENCES subjects(id)
        )
    """)
    c.execute("""
        CREATE TABLE notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject_id INTEGER,
            semester INTEGER,
            title TEXT,
            file_size INTEGER,
            channel_message_id INTEGER,
            original_path TEXT,
            FOREIGN KEY(subject_id) REFERENCES subjects(id)
        )
    """)
    c.execute("CREATE INDEX idx_notes_search ON notes(subject_id, semester)")
    c.execute("CREATE INDEX idx_notes_title ON notes(title)")

    # 1. Insert Faculties (Optional & Additional first!)
    faculty_id_map = {}
    for f_id, f_name, f_emoji, f_sub in BHU_FACULTIES:
        c.execute("""
            INSERT INTO departments (id, name, emoji, subtitle)
            VALUES (?, ?, ?, ?)
        """, (f_id, f_name, f_emoji, f_sub))
        faculty_id_map[f_name] = f_id

    # 2. Pre-seed all official departments
    subj_cache = {}
    for f_name, dept_list in BHU_DEPARTMENTS.items():
        f_id = faculty_id_map[f_name]
        for d_name, d_emoji in dept_list:
            c.execute("""
                INSERT OR IGNORE INTO subjects (department_id, parent_subject_id, name, emoji)
                VALUES (?, NULL, ?, ?)
            """, (f_id, d_name, d_emoji))
            c.execute("SELECT id FROM subjects WHERE department_id = ? AND parent_subject_id IS NULL AND name = ?", (f_id, d_name))
            subj_cache[(f_id, None, d_name)] = c.fetchone()[0]

    # Pre-seed sub-subjects under Ability Enhancement (AEC)
    opt_id = faculty_id_map["Optional & Additional (NEP)"]
    aec_id = subj_cache[(opt_id, None, "Ability Enhancement (AEC)")]
    c.execute("""
        INSERT OR IGNORE INTO subjects (department_id, parent_subject_id, name, emoji)
        VALUES (?, ?, ?, ?)
    """, (opt_id, aec_id, "English", "📖"))
    c.execute("SELECT id FROM subjects WHERE department_id = ? AND parent_subject_id = ? AND name = ?", (opt_id, aec_id, "English"))
    subj_cache[(opt_id, aec_id, "English")] = c.fetchone()[0]

    # Pre-seed sub-subjects under Skill Enhancement (SEC)
    sec_id = subj_cache[(opt_id, None, "Skill Enhancement (SEC)")]
    for sec_sub, sec_emoji in [
        ("Physics", "⚛️"),
        ("Mathematics", "📐"),
        ("English", "📖"),
        ("Hindi", "✍️"),
        ("Economics", "📈"),
        ("Sociology", "👥"),
    ]:
        c.execute("""
            INSERT OR IGNORE INTO subjects (department_id, parent_subject_id, name, emoji)
            VALUES (?, ?, ?, ?)
        """, (opt_id, sec_id, sec_sub, sec_emoji))
        c.execute("SELECT id FROM subjects WHERE department_id = ? AND parent_subject_id = ? AND name = ?", (opt_id, sec_id, sec_sub))
        subj_cache[(opt_id, sec_id, sec_sub)] = c.fetchone()[0]

    # Pre-seed sub-subjects under Value Added Courses (VAC)
    vac_id = subj_cache[(opt_id, None, "Value Added Courses (VAC)")]
    for vac_sub, vac_emoji in [
        ("Environment", "🌱"),
        ("Ayurveda", "🌿"),
        ("Theosophy & General", "🕉️"),
    ]:
        c.execute("""
            INSERT OR IGNORE INTO subjects (department_id, parent_subject_id, name, emoji)
            VALUES (?, ?, ?, ?)
        """, (opt_id, vac_id, vac_sub, vac_emoji))
        c.execute("SELECT id FROM subjects WHERE department_id = ? AND parent_subject_id = ? AND name = ?", (opt_id, vac_id, vac_sub))
        subj_cache[(opt_id, vac_id, vac_sub)] = c.fetchone()[0]

    # 3. Index notes from bot_history.json
    count = 0
    for file_path, meta in history.items():
        if meta.get("faculty") and meta.get("department"):
            fac_name, dept_name = meta["faculty"], meta["department"]
        else:
            fac_name, dept_name = map_bhu(file_path)
        f_id = faculty_id_map[fac_name]
        sem = meta.get("semester") or clean_semester(file_path)
        title = meta.get("name") or Path(file_path).name
        size = meta.get("size", 0)
        msg_id = meta.get("message_id")

        if " > " in dept_name:
            parent_name, child_name = dept_name.split(" > ", 1)
            parent_id = subj_cache[(f_id, None, parent_name)]
            subj_key = (f_id, parent_id, child_name)
            if subj_key not in subj_cache:
                c.execute("INSERT OR IGNORE INTO subjects (department_id, parent_subject_id, name, emoji) VALUES (?, ?, ?, ?)", (f_id, parent_id, child_name, "📖"))
                c.execute("SELECT id FROM subjects WHERE department_id = ? AND parent_subject_id = ? AND name = ?", (f_id, parent_id, child_name))
                subj_cache[subj_key] = c.fetchone()[0]
            subj_id = subj_cache[subj_key]
        else:
            subj_key = (f_id, None, dept_name)
            if subj_key not in subj_cache:
                c.execute("INSERT OR IGNORE INTO subjects (department_id, parent_subject_id, name, emoji) VALUES (?, NULL, ?, ?)", (f_id, dept_name, "📚"))
                c.execute("SELECT id FROM subjects WHERE department_id = ? AND parent_subject_id IS NULL AND name = ?", (f_id, dept_name))
                subj_cache[subj_key] = c.fetchone()[0]
            subj_id = subj_cache[subj_key]

        c.execute("""
            INSERT INTO notes (subject_id, semester, title, file_size, channel_message_id, original_path)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (subj_id, sem, title, size, msg_id, file_path))
        count += 1

    conn.commit()

    print("=" * 65)
    print("🎉 BHU Official Faculty & Department Database Built!")
    print(f"   📁 Database:        {DB_FILE}")
    print(f"   🏛️ Total Faculties: {len(BHU_FACULTIES)}")
    for row in c.execute("SELECT id, emoji, name, (SELECT COUNT(*) FROM subjects WHERE department_id = d.id) FROM departments d ORDER BY id"):
        print(f"   {row[1]} [{row[0]}] {row[2]}: {row[3]} departments")
    print(f"   📄 Total Notes:     {count}")
    print("=" * 65)

    conn.close()


if __name__ == "__main__":
    build_db()
