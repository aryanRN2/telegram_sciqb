# PYQ Upload & Indexing Rules (`@sciqbbot`)

Whenever the user uploads or shares a PYQ (PDF or folder), follow this exact checklist before uploading to Telegram or updating `notes.db`.

---

## 1. Extract Metadata from the PDF
Read the first page (and scan through the PDF in case **Mid Term** and **End Term** are combined into one file) to identify:
1. **Course / Subject Code** (e.g., `MATMJ32`, `PHYSE31`, `AYUVA11`, `BAKMD14`, `ENGAE31`, `CSCMD31`).
2. **Department / Category:**
   - Check if it belongs to **`01. Optional & Additional (NEP)`**:
     - `AE` / `Ability Enhancement` → `01. Ability Enhancement (AEC)` → sub-subject (e.g., `01. English`)
     - `VA` / `Value Added` → `02. Value Added Courses (VAC)`
     - `SE` / `Skill Enhancement` → `03. Skill Enhancement (SEC)` → sub-subject (`Physics`, `Mathematics`, `English`, `Hindi`, `Economics`, `Sociology`, etc.)
     - `MD` / `Multidisciplinary` → `04. Multidisciplinary (MD)`
   - Otherwise map to the official BHU Faculty & Department (e.g., `02. Faculty of Science/01. Mathematics`).
3. **Semester:** Map Roman/numeric semester (`Sem-I` → `Semester 1`, `Sem-III` → `Semester 3`, etc.).
4. **Exam Type:**
   - **`MidTerm`** (Mid-Term / Internal test, typically 1 hour / 30 marks)
   - **`EndTerm`** (End-Term / Semester exam, typically 1.5–2.5 hours / 70 marks)
   - **`MidAndEndTerm`** (if both papers are scanned together in one PDF)
5. **Academic Session:** Extract the exact session (e.g., `2024-25`, `2025-26`, `2026-27`).

---

## 2. Check for Duplicates (Before Uploading!)
Before uploading to `@sciqb`, query `notes.db` and `bot_history.json` for the **Subject Code** (and paper title).

Compare all **4 fields** together:
`Subject Code` + `Semester` + `Exam Type (MidTerm / EndTerm)` + `Session (e.g. 2025-26 vs 2026-27)`

- **Different Session** (e.g., `2025-26` already exists, new file is `2026-27`) → **NOT a duplicate.** Upload and keep both.
- **Different Exam Type** (e.g., `MidTerm` already exists, new file is `EndTerm`, or vice versa) → **NOT a duplicate.** Upload and keep both.
- **Same Code + Same Semester + Same Exam Type + Same Session** → **Already added!** Do **not** upload a duplicate; report the existing entry (`title`, `semester`, `channel_message_id`) and ask the user if they want to replace it.

---

## 3. Standard Filename Format
Use a clean, consistent filename so users can distinguish **Exam Type** and **Session** at a glance in Telegram:

```text
<COURSECODE>_<ShortTitle>_<MidTerm|EndTerm|MidAndEndTerm>_Sem<Roman>_<Session>.pdf
```

**Examples:**
- `AYUVA11_Ayurveda_MidTerm_SemI_2025-26.pdf`
- `AYUVA11_Ayurveda_EndTerm_SemI_2025-26.pdf`
- `AYUVA11_Ayurveda_EndTerm_SemI_2026-27.pdf`
- `PHYSE31_ComputationalPhysics_EndTerm_SemIII_2026-27.pdf`

---

## 4. Original Scan / Image-to-PDF Rule
- **Always upload the original paper/photos converted directly into a PDF** (never replace original scanned photos with re-typed text/LaTeX unless explicitly requested).
- If multiple page photos are provided out of order, **arrange them in exact page order (`Page 1 → Page 2 → ...`)** first, then combine them directly into a single PDF.

---

## 5. Save, Upload & Rebuild Database
1. **Place in Replica Directory:** Save the file into its exact folder inside `bot_structure_replica/` (e.g., `bot_structure_replica/01. Optional & Additional (NEP)/02. Value Added Courses (VAC)/Semester 1/`).
2. **Size Check (Telegram Bot API 50 MB limit):** If the file is `> 49.5 MB`, compress a temporary copy using Ghostscript (`/ebook`, fallback `/screen`) before uploading, while keeping the original intact.
3. **Upload to `@sciqb` (`-1003990872077`):** Send via Bot API `sendDocument` with a clear caption (`<Subject> | Semester <N> | <ExamType> (<Session>)`), and record `{name, size, message_id, uploaded_at}` in `bot_history.json`.
4. **Rebuild `notes.db`:** Run `/usr/bin/python3 build_database.py` and verify the new record appears in the expected faculty, department/sub-subject, and semester.

