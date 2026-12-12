#!/usr/bin/env python3
"""
University Notes & PYQ Telegram Bot (@sciqbbot)
Full BHU Official Faculties & Departments Integration
Features:
1. Welcome screen with [ 📚 Explore Content ] and [ 🌐 Visit our Website ].
2. Optional & Additional (NEP) placed at the VERY TOP of Explore Content.
3. 11 Official Faculties with all departments.
4. Universal [ 🏠 Home ] button on EVERY screen.
5. Pagination for Faculties, Departments, and Notes.
6. Instant file delivery via copyMessage from storage channel.
7. Quick search: /search <keyword>
"""



import os
import re
import sys
import html
import json
import time
import asyncio
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from difflib import SequenceMatcher
from pathlib import Path
from dotenv import load_dotenv

from check_pdf import check_metadata_exists, check_pdf_exists





import telegram.error
from telegram.constants import ChatAction
from telegram import (
    BotCommand,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    Update,
)
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)






BASE_DIR = Path(__file__).resolve().parent 
ENV_FILE = BASE_DIR / ".env"
DB_FILE = BASE_DIR / "notes.db"
ALIASES_FILE = BASE_DIR / "course_aliases.json"
CONTRIB_DIR = BASE_DIR / "user_contributions"
CONTRIB_LOG = CONTRIB_DIR / "contributions.json"
WEBSITE_URL = "https://www.sciqb.com"
load_dotenv(ENV_FILE)
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

_raw_admins = os.getenv("ADMIN_CHAT_IDS", os.getenv("ADMIN_CHAT_ID", "1446496928,5197990543"))
ADMIN_CHAT_IDS = [int(x.strip()) for x in _raw_admins.split(",") if x.strip().lstrip("-").isdigit()]

storage_raw = os.getenv("TELEGRAM_STORAGE_CHANNEL", "-1003990872077")
try:
    STORAGE_CHANNEL = int(storage_raw)
except ValueError:
    STORAGE_CHANNEL = storage_raw

FACULTY_PAGE_SIZE = 12  # All 11 BHU faculties fit cleanly on 1 page!
PAGE_SIZE = 8          # Department and note item pagination


def get_db():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def format_size(size_bytes):
    if not size_bytes:
        return ""
    for unit in ["B", "KB", "MB", "GB"]:
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} TB"



async def safe_edit_message(query, text, reply_markup=None, parse_mode="Markdown"):
    try:
        await query.edit_message_text(text, reply_markup=reply_markup, parse_mode=parse_mode)
    except telegram.error.BadRequest as e:
        if "Message is not modified" in str(e):
            await query.answer()
        else:
            raise e



PERSISTENT_MENU = ReplyKeyboardMarkup(
    [
        [KeyboardButton("📚 Explore Content"), KeyboardButton("🏠 Home")],
        [KeyboardButton("📤 Contribute"), KeyboardButton("🔍 Search Help")],
        [KeyboardButton("🌐 Visit Website")],
    ],
    resize_keyboard=True,
    is_persistent=True,
)


# --- 1. /start: Welcome with [Explore Content] & [Visit our Website] ---
async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["contribute_mode"] = False
    welcome_text = (
        "👋 **Welcome to Sciqb!**\n\n"
        "Your official portal for university past year question papers (PYQs), lecture notes, and syllabus materials.\n\n"
        "Choose an option below to get started:"
    )

    keyboard = [
        [InlineKeyboardButton("📚 Explore Content", callback_data="explore_1")],
        [
            InlineKeyboardButton("🔍 Search Notes / PYQs", callback_data="search_help"),
            InlineKeyboardButton("❓ How This Bot Works", callback_data="how_it_works"),
        ],
        [InlineKeyboardButton("📤 Contribute PYQ / Notes", callback_data="contribute")],
        [InlineKeyboardButton("🌐 Visit our Website", url=WEBSITE_URL)],
        [
            InlineKeyboardButton("💬 WhatsApp Group", url="https://chat.whatsapp.com/FTrqX8CyQpJ1JKZya8bJ1n?mode=gi_t"),
            InlineKeyboardButton("📢 Telegram Channel", url="https://t.me/sciqb"),
        ],
    ]

    if update.callback_query:
        await safe_edit_message(
            update.callback_query,
            welcome_text,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown",
        )
    else:
        await update.message.reply_text(
            "✨ Quick Menu is active at the bottom — tap **📚 Explore Content** or **🏠 Home** anytime!",
            reply_markup=PERSISTENT_MENU,
            parse_mode="Markdown",
        )
        await update.message.reply_text(
            welcome_text,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown",
        )


async def explore_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["contribute_mode"] = False
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT id, name, emoji FROM departments ORDER BY id")
    all_depts = c.fetchall()
    conn.close()

    keyboard = [
        [InlineKeyboardButton(f"{d['emoji']} {d['name']}", callback_data=f"dept_{d['id']}_1")]
        for d in all_depts[:FACULTY_PAGE_SIZE]
    ]
    keyboard.append([InlineKeyboardButton("🏠 Home", callback_data="home")])

    await update.message.reply_text(
        "🏛️ **Choose your Faculty / Category:**\n\n"
        "Select an option below to browse courses, departments & past year papers:",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown",
    )


async def start_contribute_mode(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["contribute_mode"] = True
    text = (
        "📤 **Contribute Notes or PYQs to Sciqb!**\n\n"
        "I'm ready to receive whatever you send right now:\n"
        "• **PDFs, PPTX, Word docs, or Photos** of question papers / notes\n"
        "• **Details or Links** (Subject, Semester, Session, & your Name for contributor credit on `sciqb.com`)\n\n"
        "👇 *Send your files or messages below! Tap Home when you're done.*"
    )
    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("✅ Done / Back to Home", callback_data="home")]])
    if update.callback_query:
        await safe_edit_message(update.callback_query, text, reply_markup=keyboard, parse_mode="Markdown")
    else:
        await update.message.reply_text(text, reply_markup=keyboard, parse_mode="Markdown")


def _append_contribution_log(entry: dict):
    CONTRIB_DIR.mkdir(parents=True, exist_ok=True)
    items = []
    if CONTRIB_LOG.exists():
        try:
            items = json.loads(CONTRIB_LOG.read_text(encoding="utf-8"))
        except Exception:
            items = []
    items.append(entry)
    CONTRIB_LOG.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")


async def reply_duplicate_found(msg, dup_source, reason, dup_info, orig_name: str):
    if dup_source == "db":
        safe_title = html.escape(dup_info["title"])
        safe_subj = html.escape(dup_info["subj_name"])
        safe_reason = html.escape(reason or "Match found")
        await msg.reply_text(
            f"ℹ️ <b>Already Available!</b> ({safe_reason})\n\n"
            f"This file was already there in Sciqb Bot:\n"
            f"📄 <b>{safe_title}</b>\n"
            f"📚 {safe_subj} (Semester {dup_info['semester']})\n\n"
            "Tap below to download it directly, or send another file!",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("📄 Download Existing File", callback_data=f"get_{dup_info['id']}")],
                [InlineKeyboardButton("🏠 Home", callback_data="home")],
            ]),
            parse_mode="HTML",
        )
    else:
        safe_orig = html.escape(orig_name)
        await msg.reply_text(
            f"ℹ️ <b>Already Submitted!</b>\n\n"
            f"<b>{safe_orig}</b> was already submitted for review and will be added soon. Thanks!\n\n"
            "You can send another file or tap 🏠 Home.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🏠 Home", callback_data="home")]]),
            parse_mode="HTML",
        )


async def _notify_admins(context: ContextTypes.DEFAULT_TYPE, text_html: str, forward_msg=None):
    """Send an instant HTML alert (and optional forwarded message) to all configured admins."""
    for admin_id in ADMIN_CHAT_IDS:
        try:
            await context.bot.send_message(chat_id=admin_id, text=text_html, parse_mode="HTML")
            if forward_msg is not None:
                await forward_msg.forward(chat_id=admin_id)
        except Exception as e:
            print(f"⚠️ Failed to notify admin {admin_id}: {e}", flush=True)


async def collect_contribution_media(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    user = update.effective_user
    uname = user.username or "no_username"
    full_name = user.full_name or "Unknown"

    ts = time.strftime("%Y%m%d_%H%M%S")
    caption = msg.caption or ""
    orig_name = ""
    saved_name = ""
    file_size = 0
    file_unique_id = ""
    item_type = "document"
    media_obj = None

    if msg.document:
        media_obj = msg.document
        orig_name = Path(msg.document.file_name or f"doc_{ts}").name
        saved_name = f"{ts}_{orig_name}"
        file_size = msg.document.file_size or 0
        file_unique_id = msg.document.file_unique_id or ""
    elif msg.photo:
        media_obj = msg.photo[-1]
        item_type = "photo"
        orig_name = f"photo_{media_obj.file_unique_id}.jpg"
        saved_name = f"{ts}_{orig_name}"
        file_size = media_obj.file_size or 0
        file_unique_id = media_obj.file_unique_id or ""
    elif msg.video:
        media_obj = msg.video
        orig_name = Path(msg.video.file_name or f"video_{ts}.mp4").name
        item_type = "video"
        saved_name = f"{ts}_{orig_name}"
        file_size = msg.video.file_size or 0
        file_unique_id = msg.video.file_unique_id or ""
    elif msg.audio:
        media_obj = msg.audio
        orig_name = Path(msg.audio.file_name or f"audio_{ts}.mp3").name
        item_type = "audio"
        saved_name = f"{ts}_{orig_name}"
        file_size = msg.audio.file_size or 0
        file_unique_id = msg.audio.file_unique_id or ""
    elif msg.voice:
        media_obj = msg.voice
        item_type = "voice"
        orig_name = f"voice_{media_obj.file_unique_id}.ogg"
        saved_name = f"{ts}_voice.ogg"
        file_size = msg.voice.file_size or 0
        file_unique_id = msg.voice.file_unique_id or ""
    else:
        return

    # 1. Fast metadata duplicate check before downloading
    dup_source, reason, dup_info = check_metadata_exists(file_unique_id, orig_name, file_size)
    if dup_source:
        await reply_duplicate_found(msg, dup_source, reason, dup_info, orig_name)
        return

    # 2. Download to temp file for deep SHA-256 + PDF Page-1 content check (fallback gracefully for >20MB files)
    safe_user_dir = CONTRIB_DIR / f"{user.id}_{re.sub(r'[^a-zA-Z0-9_-]', '_', uname)}"
    safe_user_dir.mkdir(parents=True, exist_ok=True)
    tmp_path = Path("/tmp") / f"tgcheck_{ts}_{file_unique_id}_{orig_name}"
    dest_path = None
    sig = {"sha256": "", "codes": []}
    download_note = ""
    try:
        tg_file = await media_obj.get_file()
        await tg_file.download_to_drive(custom_path=str(tmp_path))

        dup_source, reason, dup_info, sig = check_pdf_exists(tmp_path, orig_name, file_size, file_unique_id)
        if dup_source:
            tmp_path.unlink(missing_ok=True)
            await reply_duplicate_found(msg, dup_source, reason, dup_info, orig_name)
            return

        dest_path = safe_user_dir / saved_name
        tmp_path.replace(dest_path)
    except Exception as dl_err:
        tmp_path.unlink(missing_ok=True)
        download_note = f"Forwarded only (local download skipped: {dl_err})"
        print(f"⚠️ Could not download contribution locally ({orig_name}): {dl_err}", flush=True)

    _append_contribution_log({
        "user_id": user.id,
        "name": full_name,
        "username": uname,
        "type": item_type,
        "orig_name": orig_name,
        "filename": saved_name if dest_path else "",
        "file_unique_id": file_unique_id,
        "file_size": file_size,
        "sha256": sig.get("sha256", ""),
        "detected_codes": sig.get("codes", []),
        "caption": caption,
        "saved_path": str(dest_path) if dest_path else download_note,
        "received_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    })

    codes_str = ", ".join(sig.get("codes", [])) or "None"
    info_html = (
        f"📥 <b>New Contribution Received!</b>\n"
        f"👤 <b>From:</b> {html.escape(full_name)} (@{html.escape(uname)}, ID: <code>{user.id}</code>)\n"
        f"📄 <b>File:</b> <code>{html.escape(orig_name)}</code> ({format_size(file_size)})\n"
        f"🏷️ <b>Detected Codes:</b> {html.escape(codes_str)}"
    )
    if caption:
        info_html += f"\n📝 <b>Caption:</b> {html.escape(caption)}"
    if download_note:
        info_html += f"\n⚠️ <b>Local Save:</b> {html.escape(download_note)}"

    await _notify_admins(context, info_html, forward_msg=msg)

    await msg.reply_text(
        f"✅ **Received!** Thanks, {full_name}!\n"
        f"Saved `{saved_name}` for review.\n\n"
        "You can send more files/notes, or tap **🏠 Home** when done.",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🏠 Home", callback_data="home")]]),
        parse_mode="Markdown",
    )


async def persistent_menu_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (update.message.text or "").strip()
    if text == "📚 Explore Content":
        await explore_command(update, context)
    elif text == "🏠 Home":
        await start_command(update, context)
    elif text == "📤 Contribute":
        await start_contribute_mode(update, context)
    elif text == "🔍 Search Help":
        context.user_data["contribute_mode"] = False
        await update.message.reply_text(
            "🔍 **Quick Search:**\n"
            "Just type any subject, topic, or course code directly in chat!\n"
            "Examples: `matmj41`, `Calculus`, `AYUVA11`, `Physics`\n\n"
            "*(You can also use `/search <keyword>`)*",
            reply_markup=PERSISTENT_MENU,
            parse_mode="Markdown",
        )
    elif text == "🌐 Visit Website":
        context.user_data["contribute_mode"] = False
        await update.message.reply_text(
            f"🌐 Visit our website: {WEBSITE_URL}",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🌐 Open sciqb.com", url=WEBSITE_URL)]]),
        )
    elif context.user_data.get("contribute_mode"):
        user = update.effective_user
        _append_contribution_log({
            "user_id": user.id,
            "name": user.full_name or "Unknown",
            "username": user.username or "no_username",
            "type": "text",
            "text": text,
            "received_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        })
        await _notify_admins(
            context,
            (
                f"📥 <b>Contribution Note/Details</b>\n"
                f"👤 <b>From:</b> {html.escape(user.full_name or 'Unknown')} (@{html.escape(user.username or 'none')}, ID: <code>{user.id}</code>)\n\n"
                f"{html.escape(text)}"
            ),
        )
        await update.message.reply_text(
            "✅ **Details received!** Send any PDFs/photos next, or tap **🏠 Home** when done.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🏠 Home", callback_data="home")]]),
            parse_mode="Markdown",
        )
    elif text:
        await perform_search(update, context, text, page=1)



# --- 2. Explore Content: Faculties with Optional & Additional AT THE TOP ---
async def show_faculties(update: Update, page: int = 1):
    query = update.callback_query
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT id, name, emoji, subtitle FROM departments ORDER BY id")
    all_depts = c.fetchall()
    conn.close()

    total_depts = len(all_depts)
    total_pages = max(1, (total_depts + FACULTY_PAGE_SIZE - 1) // FACULTY_PAGE_SIZE)
    page = max(1, min(page, total_pages))

    start_idx = (page - 1) * FACULTY_PAGE_SIZE
    page_depts = all_depts[start_idx : start_idx + FACULTY_PAGE_SIZE]

    keyboard = []
    for d in page_depts:
        keyboard.append([
            InlineKeyboardButton(f"{d['emoji']} {d['name']}", callback_data=f"dept_{d['id']}_1")
        ])

    nav_buttons = []
    if page > 1:
        nav_buttons.append(InlineKeyboardButton("⬅️ Prev", callback_data=f"explore_{page - 1}"))
    if total_pages > 1:
        nav_buttons.append(InlineKeyboardButton(f"📄 {page}/{total_pages}", callback_data="noop"))
    if page < total_pages:
        nav_buttons.append(InlineKeyboardButton("Next ➡️", callback_data=f"explore_{page + 1}"))

    if nav_buttons:
        keyboard.append(nav_buttons)

    # Universal Home Button
    keyboard.append([InlineKeyboardButton("🏠 Home", callback_data="home")])

    text = (
        "🏛️ **Choose your Faculty / Category:**\n\n"
        "Select an option below to browse courses, departments & past year papers:"
    )

    await safe_edit_message(
        query,
        text,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown",
    )


# --- 3. Department / Course Category Selection ---
async def show_subjects(update: Update, dept_id: int, page: int = 1):
    query = update.callback_query
    conn = get_db()
    c = conn.cursor()

    c.execute("SELECT name, emoji, subtitle FROM departments WHERE id = ?", (dept_id,))
    dept_row = c.fetchone()
    if not dept_row:
        conn.close()
        await query.answer("Faculty not found.", show_alert=True)
        return

    dept_name = dept_row["name"]
    dept_emoji = dept_row["emoji"]
    dept_sub = dept_row["subtitle"] or ""

    c.execute("SELECT id, name, emoji FROM subjects WHERE department_id = ? AND parent_subject_id IS NULL ORDER BY id", (dept_id,))
    all_subjects = c.fetchall()
    conn.close()

    total_subjs = len(all_subjects)

    if total_subjs == 0:
        keyboard = [
            [
                InlineKeyboardButton("⬅️ Back to Faculties", callback_data="explore_1"),
                InlineKeyboardButton("🏠 Home", callback_data="home"),
            ]
        ]
        soon_text = (
            f"{dept_emoji} **{dept_name}**\n\n"
            f"_{dept_sub}_\n\n"
            "⏳ **Courses for this faculty are currently being curated and will be uploaded soon!**"
        )
        await safe_edit_message(query, soon_text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
        return

    total_pages = max(1, (total_subjs + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(1, min(page, total_pages))

    start_idx = (page - 1) * PAGE_SIZE
    page_subjects = all_subjects[start_idx : start_idx + PAGE_SIZE]

    keyboard = []
    for s in page_subjects:
        s_emoji = s["emoji"] or "📚"
        keyboard.append([
            InlineKeyboardButton(f"{s_emoji} {s['name']}", callback_data=f"subj_{s['id']}")
        ])

    nav_buttons = []
    if page > 1:
        nav_buttons.append(InlineKeyboardButton("⬅️ Prev", callback_data=f"dept_{dept_id}_{page - 1}"))
    if total_pages > 1:
        nav_buttons.append(InlineKeyboardButton(f"📄 {page}/{total_pages}", callback_data="noop"))
    if page < total_pages:
        nav_buttons.append(InlineKeyboardButton("Next ➡️", callback_data=f"dept_{dept_id}_{page + 1}"))

    if nav_buttons:
        keyboard.append(nav_buttons)

    # Bottom navigation: Back + Home
    keyboard.append([
        InlineKeyboardButton("⬅️ Back to Faculties", callback_data="explore_1"),
        InlineKeyboardButton("🏠 Home", callback_data="home"),
    ])

    if "Optional" in dept_name:
        text = (
            f"{dept_emoji} **{dept_name}**\n\n"
            "Select an Optional & Additional course category below to browse PYQs:\n\n"
            "👇 **Select Course Category:**"
        )
    else:
        text = (
            f"{dept_emoji} **{dept_name}**\n"
            f"_{dept_sub}_\n\n"
            "👇 **Select your Department / Subject:**"
        )

    await safe_edit_message(query, text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")


# --- 4. Sub-Subject or Semester Selection ---
async def show_semesters(update: Update, subj_id: int):
    query = update.callback_query
    conn = get_db()
    c = conn.cursor()

    c.execute("""
        SELECT s.name as subj_name, s.emoji as subj_emoji, s.parent_subject_id,
               s.department_id, d.name as dept_name, d.emoji as dept_emoji,
               p.name as parent_name
        FROM subjects s
        JOIN departments d ON s.department_id = d.id
        LEFT JOIN subjects p ON s.parent_subject_id = p.id
        WHERE s.id = ?
    """, (subj_id,))
    info = c.fetchone()
    if not info:
        conn.close()
        await query.answer("Subject not found.", show_alert=True)
        return

    subj_emoji = info["subj_emoji"] or "📚"
    dept_name = info["dept_name"]
    is_optional = "Optional" in dept_name

    # Check if this subject has sub-subjects (e.g. Ability Enhancement (AEC) -> English)
    c.execute("SELECT id, name, emoji FROM subjects WHERE parent_subject_id = ? ORDER BY id", (subj_id,))
    child_subjects = c.fetchall()

    if child_subjects:
        conn.close()
        keyboard = []
        for cs in child_subjects:
            cs_emoji = cs["emoji"] or "📚"
            keyboard.append([
                InlineKeyboardButton(f"{cs_emoji} {cs['name']}", callback_data=f"subj_{cs['id']}")
            ])
        back_label = "⬅️ Back to Categories" if is_optional else f"⬅️ Back to {dept_name}"
        keyboard.append([
            InlineKeyboardButton(back_label, callback_data=f"dept_{info['department_id']}_1"),
            InlineKeyboardButton("🏠 Home", callback_data="home"),
        ])
        text = (
            f"{subj_emoji} **{info['subj_name']}**\n"
            f"🏛️ _{dept_name}_\n\n"
            "👇 **Select your Subject / Language:**"
        )
        await safe_edit_message(query, text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
        return

    c.execute("SELECT DISTINCT semester FROM notes WHERE subject_id = ? ORDER BY semester", (subj_id,))
    sems = [row["semester"] for row in c.fetchall()]
    conn.close()

    if info["parent_subject_id"]:
        back_label = f"⬅️ Back to {info['parent_name']}"
        back_cb = f"subj_{info['parent_subject_id']}"
    else:
        back_label = "⬅️ Back to Categories" if is_optional else f"⬅️ Back to {dept_name}"
        back_cb = f"dept_{info['department_id']}_1"

    if not sems:
        keyboard = [
            [
                InlineKeyboardButton(back_label, callback_data=back_cb),
                InlineKeyboardButton("🏠 Home", callback_data="home"),
            ]
        ]
        empty_text = (
            f"{subj_emoji} **{info['subj_name']}**\n"
            f"🏛️ _{dept_name}_\n\n"
            "⏳ **Notes & Past Year Papers for this course are currently being uploaded!**\n"
            "Check back soon or explore other courses."
        )
        await safe_edit_message(query, empty_text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
        return

    keyboard = []
    sem_buttons = []
    for sem in sems:
        sem_buttons.append(
            InlineKeyboardButton(f"Semester {sem}", callback_data=f"sem_{subj_id}_{sem}_1")
        )
    for i in range(0, len(sem_buttons), 2):
        keyboard.append(sem_buttons[i : i + 2])

    keyboard.append([
        InlineKeyboardButton(back_label, callback_data=back_cb),
        InlineKeyboardButton("🏠 Home", callback_data="home"),
    ])

    header_sub = f"{info['parent_name']} • {dept_name}" if info["parent_subject_id"] else dept_name
    text = (
        f"{subj_emoji} **{info['subj_name']}**\n"
        f"🏛️ _{header_sub}_\n\n"
        "👇 **Select your Semester:**"
    )
    await safe_edit_message(query, text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")


# --- 5. Notes List (With Pagination) ---
async def show_notes(update: Update, subj_id: int, sem: int, page: int = 1):
    query = update.callback_query
    conn = get_db()
    c = conn.cursor()

    c.execute("SELECT name, emoji, department_id FROM subjects WHERE id = ?", (subj_id,))
    subj_row = c.fetchone()
    if not subj_row:
        conn.close()
        await query.answer("Subject not found.", show_alert=True)
        return

    subj_name = subj_row["name"]
    subj_emoji = subj_row["emoji"] or "📚"

    c.execute("""
        SELECT id, title, file_size FROM notes
        WHERE subject_id = ? AND semester = ?
        ORDER BY title
    """, (subj_id, sem))
    all_notes = c.fetchall()
    conn.close()

    total_notes = len(all_notes)
    total_pages = max(1, (total_notes + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(1, min(page, total_pages))

    start_idx = (page - 1) * PAGE_SIZE
    page_notes = all_notes[start_idx : start_idx + PAGE_SIZE]

    keyboard = []
    for n in page_notes:
        sz_str = f" ({format_size(n['file_size'])})" if n['file_size'] else ""
        short_title = n["title"][:38] + ("…" if len(n["title"]) > 38 else "")
        keyboard.append([
            InlineKeyboardButton(f"📄 {short_title}{sz_str}", callback_data=f"get_{n['id']}")
        ])

    nav_buttons = []
    if page > 1:
        nav_buttons.append(InlineKeyboardButton("⬅️ Prev", callback_data=f"sem_{subj_id}_{sem}_{page - 1}"))
    if total_pages > 1:
        nav_buttons.append(InlineKeyboardButton(f"📄 {page}/{total_pages}", callback_data="noop"))
    if page < total_pages:
        nav_buttons.append(InlineKeyboardButton("Next ➡️", callback_data=f"sem_{subj_id}_{sem}_{page + 1}"))

    if nav_buttons:
        keyboard.append(nav_buttons)

    keyboard.append([
        InlineKeyboardButton("⬅️ Back to Semesters", callback_data=f"subj_{subj_id}"),
        InlineKeyboardButton("🏠 Home", callback_data="home"),
    ])

    text = (
        f"{subj_emoji} **{subj_name}** | **Semester {sem}**\n"
        f"Found **{total_notes}** note(s) & paper(s):\n\n"
        f"👇 *Click any paper below to download instantly:*"
    )
    await safe_edit_message(query, text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")


# --- 6. Deliver Note via copyMessage ---
async def deliver_note(update: Update, note_id: int, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer("⚡ Sending your note...")

    conn = get_db()
    c = conn.cursor()
    c.execute("""
        SELECT n.title, n.channel_message_id, s.name as subj_name, n.semester
        FROM notes n
        JOIN subjects s ON n.subject_id = s.id
        WHERE n.id = ?
    """, (note_id,))
    row = c.fetchone()
    conn.close()

    if not row or not row["channel_message_id"]:
        await query.message.reply_text("⚠️ Could not locate this file in the storage channel.")
        return

    chat_id = query.message.chat_id
    msg_id = row["channel_message_id"]
    safe_title = html.escape(row['title'])
    safe_subj = html.escape(row['subj_name'])
    progress_msg = None

    try:
        try:
            await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.UPLOAD_DOCUMENT)
        except Exception:
            pass
        try:
            progress_msg = await query.message.reply_text(
                f"⏳ Preparing <b>{safe_title}</b>...\n<code>[████░░░░░░] 40%</code>",
                parse_mode="HTML",
            )
            await asyncio.sleep(0.2)
            await progress_msg.edit_text(
                f"📤 Sending <b>{safe_title}</b>...\n<code>[██████████] 100%</code>",
                parse_mode="HTML",
            )
        except Exception:
            pass

        file_actions = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("📚 Browse More", callback_data="explore_1"),
                InlineKeyboardButton("🏠 Home", callback_data="home"),
            ]
        ])
        await context.bot.copy_message(
            chat_id=chat_id,
            from_chat_id=STORAGE_CHANNEL,
            message_id=msg_id,
            caption=f"📄 <b>{safe_title}</b>\n📚 {safe_subj} (Semester {row['semester']})\n\n🌟 Provided by @sciqb",
            parse_mode="HTML",
            reply_markup=file_actions,
        )
        if progress_msg:
            try:
                await progress_msg.delete()
            except Exception:
                pass
    except Exception as e:
        if progress_msg:
            try:
                await progress_msg.delete()
            except Exception:
                pass
        await query.message.reply_text(
            f"⚠️ Could not deliver file: {e}\nMake sure @sciqbbot is an administrator in the channel."
        )



COURSE_ALIASES = {
    "matmj11": ["calculus", "matmj11", "matmn11"],
    "matmn11": ["calculus", "matmn11", "matmj11"],
    "matmj21": ["algebra", "matmj21", "matmn21"],
    "matmn21": ["algebra", "matmn21", "matmj21"],
    "matmj31": ["linear algebra", "matmj31"],
    "matmj32": ["analysis", "matmj32"],
    "matmj41": ["calculus of several variable", "several variable", "matmj41"],
    "matmj42": ["vector and tensor", "tensor analysis", "matmj42"],
    "matmj43": ["differential equation", "matmj43"],
    "matmn41": ["differential equation", "matmn41"],
    "matmj44": ["mechanics", "dynamics", "matmj44"],
    "matmj51": ["abstract algebra", "group", "ring", "matmj51"],
    "matmj52": ["metric space", "matmj52"],
    "matmj53": ["analytic geometry", "analytical geometry", "polar conics", "matmj53"],
    "matmj54": ["numerical analysis", "matmj54"],
    "physe31": ["computational physics", "physe31"],
    "ayuva11": ["ayurveda", "ayuva11", "bhuva"],
    "engae11": ["writing skills", "engae-11", "engae11"],
    "engae21": ["listening", "speaking skills", "engae-21", "engae21"],
    "engae31": ["reading skills", "engae-31", "engae31"],
    "cscmd11": ["fundamentals of computing", "cscmd11"],
    "cscmd21": ["introduction to information technology", "cscmd21"],
    "cscmd31": ["cyber security", "cscmd31"],
    "bakmd14": ["lokavidya", "bakmd14"],
    "aihmd11": ["world civilization", "aihmd11"],
    "hismd31": ["foundational texts", "hismd31"],
}


if ALIASES_FILE.exists():
    try:
        _loaded_aliases = json.loads(ALIASES_FILE.read_text(encoding="utf-8"))
        for _k, _v in _loaded_aliases.items():
            if _k not in COURSE_ALIASES:
                COURSE_ALIASES[_k] = _v
    except Exception:
        pass

SUBJECT_SHORTHANDS = {
    "maths": "mathematics",
    "math": "mathematics",
    "chem": "chemistry",
    "phy": "physics",
    "phys": "physics",
    "stat": "statistics",
    "stats": "statistics",
    "zoo": "zoology",
    "bot": "botany",
    "cs": "computer science",
    "eco": "economics",
    "econ": "economics",
    "pol": "political science",
    "polsci": "political science",
    "soc": "sociology",
    "psy": "psychology",
    "psych": "psychology",
    "hist": "history",
    "geo": "geography",
    "geog": "geography",
    "geol": "geology",
    "eng": "english",
    "hin": "hindi",
    "comm": "commerce",
    "bcom": "commerce",
    "env": "environment",
    "evs": "environment",
    "aihc": "archaeology",
    "ayur": "ayurveda",
    "phil": "philosophy",
    "bio": "biochemistry",
    "biotech": "bio-technology",
}

ROMAN_SEM = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8}
SEM_QUERY_RE = re.compile(
    r"\b(?:sem(?:ester)?\s*[-_.]?\s*([1-8]|viii|vii|vi|iv|iii|ii|i|v)|([1-8])\s*(?:st|nd|rd|th)?\s*sem(?:ester)?)\b",
    re.IGNORECASE,
)

_SEARCH_CACHE = {"mtime": 0.0, "entries": []}


def _get_search_index():
    mtime = DB_FILE.stat().st_mtime if DB_FILE.exists() else 0.0
    if _SEARCH_CACHE["mtime"] != mtime:
        conn = get_db()
        rows = conn.execute("""
            SELECT n.id, n.title, n.semester, n.file_size, n.original_path,
                   s.name as subj_name, COALESCE(p.name, '') as parent_name, d.name as dept_name
            FROM notes n
            JOIN subjects s ON n.subject_id = s.id
            JOIN departments d ON s.department_id = d.id
            LEFT JOIN subjects p ON s.parent_subject_id = p.id
            ORDER BY n.semester, n.title
        """).fetchall()
        conn.close()
        entries = []
        for r in rows:
            subj_low = f"{r['subj_name']} {r['parent_name']} {r['dept_name']}".lower()
            hay = f"{r['title']} {r['original_path'] or ''} {subj_low} semester {r['semester']} sem {r['semester']}".lower()
            hay_norm = hay.replace("_", " ").replace("-", " ")
            hay_compact = hay_norm.replace(" ", "")
            hay_words = set(hay_norm.replace("/", " ").replace(".", " ").replace(",", " ").split())
            entries.append((dict(r), subj_low, hay_norm, hay_compact, hay_words))
        _SEARCH_CACHE["mtime"] = mtime
        _SEARCH_CACHE["entries"] = entries
    return _SEARCH_CACHE["entries"]


def run_search_query(raw_query: str):
    q_clean = raw_query.strip()
    q_low = q_clean.lower()

    # Extract explicit semester filter if present (e.g., "maths sem 5", "5th sem chem", "sem v")
    target_sem = None
    m_sem = SEM_QUERY_RE.search(q_low)
    if m_sem:
        val = (m_sem.group(1) or m_sem.group(2)).lower()
        target_sem = ROMAN_SEM[val] if val in ROMAN_SEM else int(val)
        q_without_sem = (q_low[:m_sem.start()] + " " + q_low[m_sem.end():]).strip()
    else:
        q_without_sem = q_low

    q_effective = q_without_sem or q_low
    q_code = q_effective.replace("-", "").replace(" ", "").replace("_", "")
    alias_terms = COURSE_ALIASES.get(q_code, [])

    stop_words = {"notes", "note", "pyq", "pyqs", "pdf", "paper", "papers", "for", "of", "and", "the", "in", "all", "material", "materials"}
    raw_tokens = [t for t in q_without_sem.replace("_", " ").replace("-", " ").split() if t and t not in stop_words]
    # Expand common subject shorthands (e.g., maths -> mathematics, chem -> chemistry)
    q_tokens = []
    for t in raw_tokens:
        expanded = SUBJECT_SHORTHANDS.get(t, t)
        for part in expanded.split():
            if part not in q_tokens:
                q_tokens.append(part)

    expanded_phrase = " ".join(q_tokens)

    scored = []
    for r, subj_low, hay_norm, hay_compact, hay_words in _get_search_index():
        if target_sem is not None and r["semester"] != target_sem:
            continue

        # Query was only a semester (e.g. "sem 5") -> return all notes in that semester
        if target_sem is not None and not q_tokens:
            scored.append((40.0, r))
            continue

        score = 0.0
        # 1. Subject name exact/shorthand match (e.g. "maths sem 5" -> all Mathematics Sem 5 notes!)
        if expanded_phrase and expanded_phrase in subj_low:
            score += 150.0
        elif q_effective in hay_norm or (q_code and q_code in hay_compact):
            score += 100.0

        # 2. Course-code alias match (e.g. "matmj41" -> Calculus of Several Variables)
        if score == 0.0:
            for alias in alias_terms:
                if alias in hay_norm:
                    score += 80.0
                    break

        # 3. Token-by-token + fuzzy match (handles typos like "abstract algrbra")
        if score == 0.0 and q_tokens:
            matched_tokens = 0
            token_sim_sum = 0.0
            for qt in q_tokens:
                if qt in hay_norm:
                    matched_tokens += 1
                    token_sim_sum += 1.0
                elif len(qt) >= 4:
                    best = max((SequenceMatcher(None, qt, hw).ratio() for hw in hay_words if abs(len(hw) - len(qt)) <= 3), default=0.0)
                    if best >= 0.78:
                        matched_tokens += 1
                        token_sim_sum += best
            if matched_tokens == len(q_tokens):
                score = 50.0 + token_sim_sum * 10.0

        if score > 0:
            scored.append((score, r))

    scored.sort(key=lambda x: (-x[0], x[1]["semester"], x[1]["title"]))
    return [r for _, r in scored]


async def perform_search(update: Update, context: ContextTypes.DEFAULT_TYPE, query_str: str, page: int = 1):
    context.user_data["last_search"] = query_str
    loading_msg = None

    if update.callback_query:
        try:
            await update.callback_query.answer("🔍 Searching...")
        except Exception:
            pass
    elif update.message:
        try:
            await context.bot.send_chat_action(chat_id=update.effective_chat.id, action=ChatAction.TYPING)
        except Exception:
            pass
        try:
            safe_q = html.escape(query_str)
            loading_msg = await update.message.reply_text(
                f"🔍 Searching for <b>'{safe_q}'</b>...\n<code>[██░░░░░░░░] 20%</code>",
                parse_mode="HTML",
            )
        except Exception:
            loading_msg = None

    results = run_search_query(query_str)

    if loading_msg:
        try:
            safe_q = html.escape(query_str)
            await asyncio.sleep(0.18)
            await loading_msg.edit_text(
                f"🔍 Matching course codes &amp; notes for <b>'{safe_q}'</b>...\n<code>[███████░░░] 70%</code>",
                parse_mode="HTML",
            )
            await asyncio.sleep(0.18)
            await loading_msg.edit_text(
                f"✅ Preparing results for <b>'{safe_q}'</b>...\n<code>[██████████] 100%</code>",
                parse_mode="HTML",
            )
        except Exception:
            pass

    if not results:
        msg = (
            f"❌ No notes found matching **'{query_str}'**.\n\n"
            "Try another keyword or course code (e.g. `Calculus`, `matmj41`, `Physics`, `AYUVA11`)."
        )
        empty_kb = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("📚 Explore Content", callback_data="explore_1"),
                InlineKeyboardButton("🏠 Home", callback_data="home"),
            ]
        ])
        if update.callback_query:
            await safe_edit_message(update.callback_query, msg, reply_markup=empty_kb, parse_mode="Markdown")
        elif loading_msg:
            await loading_msg.edit_text(msg, reply_markup=empty_kb, parse_mode="Markdown")
        else:
            await update.message.reply_text(msg, reply_markup=PERSISTENT_MENU, parse_mode="Markdown")
        return

    total = len(results)
    total_pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(1, min(page, total_pages))
    start_idx = (page - 1) * PAGE_SIZE
    page_results = results[start_idx : start_idx + PAGE_SIZE]

    keyboard = []
    for r in page_results:
        sz_str = f" ({format_size(r['file_size'])})" if r["file_size"] else ""
        short_title = r["title"][:34] + ("…" if len(r["title"]) > 34 else "")
        keyboard.append([
            InlineKeyboardButton(f"📄 {short_title} (Sem {r['semester']}){sz_str}", callback_data=f"get_{r['id']}")
        ])

    nav_buttons = []
    if page > 1:
        nav_buttons.append(InlineKeyboardButton("⬅️ Prev", callback_data=f"sp_{page - 1}"))
    if total_pages > 1:
        nav_buttons.append(InlineKeyboardButton(f"📄 {page}/{total_pages}", callback_data="noop"))
    if page < total_pages:
        nav_buttons.append(InlineKeyboardButton("Next ➡️", callback_data=f"sp_{page + 1}"))
    if nav_buttons:
        keyboard.append(nav_buttons)

    keyboard.append([
        InlineKeyboardButton("📚 Explore Content", callback_data="explore_1"),
        InlineKeyboardButton("🏠 Home", callback_data="home"),
    ])

    text = (
        f"🔍 Found **{total}** match(es) for **'{query_str}'**:\n"
        "👇 *Click any file below to download:*"
    )

    if update.callback_query:
        await safe_edit_message(update.callback_query, text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
    elif loading_msg:
        await loading_msg.edit_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
    else:
        await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")


# --- 7. Quick Search Command ---
async def search_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text(
            "🔍 **Quick Search:**\nJust type any subject, topic, or course code (like `matmj41` or `Calculus`) directly in chat, or use `/search <keyword>`.",
            parse_mode="Markdown",
        )
        return

    query_str = " ".join(context.args).strip()
    await perform_search(update, context, query_str, page=1)


async def show_search_help(update: Update):
    query = update.callback_query
    text = (
        "🔍 **Smart Search — How to Find Any PDF Instantly**\n\n"
        "Just **type your query directly in this chat** (no `/search` command needed!):\n"
        "• **By Course Code:** `matmj41`, `PHYSE31`, `AYUVA11`, `BAKMD14`\n"
        "• **By Subject / Topic:** `Abstract Algebra`, `Calculus`, `Thermodynamics`, `Sociology`\n"
        "• **Typo-Friendly:** Even partial or misspelled words like `abstract algrbra` work!\n\n"
        "👇 *Try typing a keyword below or tap an example:*"
    )
    keyboard = [
        [
            InlineKeyboardButton("🔎 Try: matmj41", callback_data="quick_matmj41"),
            InlineKeyboardButton("🔎 Try: Abstract Algebra", callback_data="quick_abstract algebra"),
        ],
        [
            InlineKeyboardButton("📚 Explore Content", callback_data="explore_1"),
            InlineKeyboardButton("🏠 Home", callback_data="home"),
        ],
    ]
    await safe_edit_message(query, text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")


async def show_how_it_works(update: Update):
    query = update.callback_query
    text = (
        "❓ **How This Bot Works**\n\n"
        "1️⃣ **Browse by Department:**\n"
        "Tap **📚 Explore Content** → choose your **Faculty / NEP Category** → **Subject** → **Semester** → click any file to download instantly.\n\n"
        "2️⃣ **Instant Smart Search:**\n"
        "Type any **subject name, topic, or BHU course code** (e.g., `matmj41`, `Abstract Algebra`, `AYUVA11`) directly in chat — the bot searches 3,700+ files and 780+ course codes!\n\n"
        "3️⃣ **Zero Scrolling Needed:**\n"
        "Use the permanent menu bar at the bottom or the **Browse More / Home** buttons under every downloaded file anytime.\n\n"
        "🌐 **Website:** https://www.sciqb.com"
    )
    keyboard = [
        [
            InlineKeyboardButton("📚 Explore Content", callback_data="explore_1"),
            InlineKeyboardButton("🔍 Search", callback_data="search_help"),
        ],
        [InlineKeyboardButton("🏠 Home", callback_data="home")],
    ]
    await safe_edit_message(query, text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")


# --- Master Callback Handler ---
async def callback_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    data = query.data

    if data == "noop":
        await query.answer()
        return

    if data == "home":
        await start_command(update, context)
    elif data == "contribute":
        await start_contribute_mode(update, context)
    elif data == "search_help":
        await show_search_help(update)
    elif data == "how_it_works":
        await show_how_it_works(update)
    elif data.startswith("quick_"):
        q_str = data.split("_", 1)[1]
        await perform_search(update, context, q_str, page=1)
    elif data.startswith("explore_"):
        page = int(data.split("_")[1])
        await show_faculties(update, page)
    elif data == "explore":
        await show_faculties(update, 1)
    elif data.startswith("dept_"):
        parts = data.split("_")
        dept_id = int(parts[1])
        page = int(parts[2]) if len(parts) > 2 else 1
        await show_subjects(update, dept_id, page)
    elif data.startswith("subj_"):
        subj_id = int(data.split("_")[1])
        await show_semesters(update, subj_id)
    elif data.startswith("sem_"):
        parts = data.split("_")
        subj_id = int(parts[1])
        sem = int(parts[2])
        page = int(parts[3]) if len(parts) > 3 else 1
        await show_notes(update, subj_id, sem, page)
    elif data.startswith("sp_"):
        page = int(data.split("_")[1])
        last_q = context.user_data.get("last_search", "")
        if last_q:
            await perform_search(update, context, last_q, page=page)
        else:
            await query.answer("Please type your search again.", show_alert=True)
    elif data.startswith("get_"):
        note_id = int(data.split("_")[1])
        await deliver_note(update, note_id, context)


async def post_init(app):
    await app.bot.set_my_commands([
        BotCommand("start", "Open Home Menu"),
        BotCommand("explore", "Browse Faculties & Courses"),
        BotCommand("contribute", "Contribute PYQs or Notes"),
        BotCommand("search", "Search notes or PYQs"),
    ])


def _start_health_server(port: int):
    """Bind $PORT for Render Web Service health checks while bot runs polling."""
    class _HealthHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            body = b'{"status":"ok","bot":"@sciqbbot"}\n'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_HEAD(self):
            body = b'{"status":"ok","bot":"@sciqbbot"}\n'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()

        def log_message(self, format, *args):
            return

    server = ThreadingHTTPServer(("0.0.0.0", port), _HealthHandler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    print(f"🌐 Health server listening on 0.0.0.0:{port}")
    return server


def main():
    if not BOT_TOKEN:
        print("❌ Error: TELEGRAM_BOT_TOKEN not found in .env")
        sys.exit(1)

    CONTRIB_DIR.mkdir(parents=True, exist_ok=True)

    port_raw = os.getenv("PORT", "").strip()
    if port_raw.isdigit():
        _start_health_server(int(port_raw))

    print("=" * 65)
    print("🤖 Sciqb University Notes Bot is starting up...")
    print(f"🎯 Storage Channel: {STORAGE_CHANNEL}")
    print(f"🔔 Admin Alerts:    {ADMIN_CHAT_IDS}")
    print(f"💾 Database:        {DB_FILE}")
    print(f"🌐 Website:         {WEBSITE_URL}")
    print("=" * 65)

    app = ApplicationBuilder().token(BOT_TOKEN).concurrent_updates(True).post_init(post_init).build()
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("explore", explore_command))
    app.add_handler(CommandHandler("contribute", start_contribute_mode))
    app.add_handler(CommandHandler("search", search_command))
    app.add_handler(CallbackQueryHandler(callback_router))
    app.add_handler(
        MessageHandler(
            filters.Document.ALL | filters.PHOTO | filters.VIDEO | filters.AUDIO | filters.VOICE,
            collect_contribution_media,
        )
    )
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, persistent_menu_handler))

    print("🚀 Bot is live! Press Ctrl+C to stop.")
    app.run_polling()


if __name__ == "__main__":
    main()
