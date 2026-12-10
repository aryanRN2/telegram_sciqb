#!/usr/bin/env python3
"""
Telegram File Uploader
A CLI tool to upload files/folders to Telegram with real-time progress, rate-limit handling, and resume support.
"""

import os
import sys
import time
import json
import argparse
import hashlib
from pathlib import Path
import requests
try:
    from dotenv import load_dotenv, set_key
except ImportError:
    def load_dotenv(dotenv_path=None):
        target = Path(dotenv_path) if dotenv_path else Path(".env")
        if target.exists():
            with open(target, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        k, v = line.split("=", 1)
                        k = k.strip()
                        v = v.strip().strip("'\"")
                        if k and k not in os.environ:
                            os.environ[k] = v

    def set_key(dotenv_path, key_to_set, value_to_set):
        target = Path(dotenv_path)
        lines = []
        if target.exists():
            with open(target, "r", encoding="utf-8") as f:
                lines = f.readlines()
        found = False
        new_lines = []
        for line in lines:
            if line.strip().startswith(f"{key_to_set}="):
                new_lines.append(f"{key_to_set}={value_to_set}\n")
                found = True
            else:
                new_lines.append(line)
        if not found:
            new_lines.append(f"{key_to_set}={value_to_set}\n")
        with open(target, "w", encoding="utf-8") as f:
            f.writelines(new_lines)

try:
    from tqdm import tqdm
except ImportError:
    tqdm = None

try:
    from requests_toolbelt import MultipartEncoder, MultipartEncoderMonitor
except ImportError:
    MultipartEncoder = None
    MultipartEncoderMonitor = None

ENV_FILE = Path(__file__).resolve().parent / ".env"
HISTORY_FILE = Path(__file__).resolve().parent / "upload_history.json"
MAX_BOT_FILE_SIZE = 50 * 1024 * 1024  # 50 MB in bytes

DEFAULT_IGNORED_DIRS = {
    ".git",
    "node_modules",
    "__pycache__",
    ".idea",
    ".vscode",
    "venv",
    ".venv",
    ".gemini",
}

DEFAULT_IGNORED_FILES = {
    ".DS_Store",
    ".env",
    ".env.example",
    "upload_history.json",
    "uploader.py",
}


def load_credentials():
    load_dotenv(dotenv_path=ENV_FILE)
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")
    return token, chat_id


def format_size(size_bytes):
    for unit in ["B", "KB", "MB", "GB"]:
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} TB"


def load_history():
    if HISTORY_FILE.exists():
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def save_history(history):
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2, ensure_ascii=False)


def run_setup():
    print("=" * 60)
    print("🤖 Telegram Bot & Chat ID Setup Wizard")
    print("=" * 60)
    print("\nStep 1: Get your Bot Token from @BotFather on Telegram")
    print("  1. Open Telegram and search for: @BotFather (verified bot)")
    print("  2. Click 'Start' or send /start")
    print("  3. Send /newbot and choose a Name and Username (ending in 'bot')")
    print("  4. Copy the API Token (e.g., 123456789:ABCdefGhIJKlmNoPQRsTUVwxyZ)\n")

    existing_token, _ = load_credentials()
    default_prompt = f" (press Enter to use saved token)" if existing_token else ""
    token_input = input(f"Enter your Telegram Bot Token{default_prompt}: ").strip()
    token = token_input or existing_token
    if not token:
        print("❌ Error: Token cannot be empty.")
        return False

    print("\n🔍 Verifying Bot Token...")
    try:
        res = requests.get(f"https://api.telegram.org/bot{token}/getMe", timeout=10)
        data = res.json()
        if not data.get("ok"):
            print(f"❌ Invalid token: {data.get('description', 'Unknown error')}")
            return False
        bot_user = data["result"]
        bot_username = bot_user.get("username", "Unknown")
        bot_first_name = bot_user.get("first_name", "")
        print(f"✅ Verified bot: {bot_first_name} (@{bot_username})")
    except Exception as e:
        print(f"❌ Connection error: {e}")
        return False

    print("\n" + "-" * 60)
    print("Step 2: Connect your Telegram Chat ID")
    print(f"  👉 Open Telegram and go to: https://t.me/{bot_username}")
    print("  👉 Click 'START' or send any message to your bot now.")
    print("-" * 60)

    print("\n⏳ Listening for messages to your bot (waiting up to 60s)...")
    chat_id = None
    chat_title = None

    # Clear old updates first if any, or read offset
    last_update_id = 0
    try:
        init_updates = requests.get(f"https://api.telegram.org/bot{token}/getUpdates", timeout=10).json()
        if init_updates.get("ok") and init_updates.get("result"):
            last_update_id = init_updates["result"][-1]["update_id"]
    except Exception:
        pass

    start_time = time.time()
    while time.time() - start_time < 60:
        try:
            updates_res = requests.get(
                f"https://api.telegram.org/bot{token}/getUpdates",
                params={"offset": last_update_id + 1, "timeout": 5},
                timeout=10,
            )
            data = updates_res.json()
            if data.get("ok") and data.get("result"):
                for upd in data["result"]:
                    msg = upd.get("message") or upd.get("channel_post") or upd.get("edited_message")
                    if msg and "chat" in msg:
                        chat_id = str(msg["chat"]["id"])
                        chat_title = msg["chat"].get("first_name") or msg["chat"].get("title") or chat_id
                        break
            if chat_id:
                break
        except Exception:
            pass
        time.sleep(1.5)

    if not chat_id:
        print("\n⚠️ Couldn't automatically detect a message.")
        manual_id = input("If you know your Chat ID (e.g. from @userinfobot), enter it here (or press Enter to cancel): ").strip()
        if manual_id:
            chat_id = manual_id
            chat_title = "Manual ID"
        else:
            print("❌ Setup incomplete. Please start the bot and run --setup again.")
            return False

    print(f"✅ Found Chat ID: {chat_id} ({chat_title})")

    # Save to .env
    set_key(str(ENV_FILE), "TELEGRAM_BOT_TOKEN", token)
    set_key(str(ENV_FILE), "TELEGRAM_CHAT_ID", chat_id)
    print(f"\n💾 Saved credentials to {ENV_FILE.name}!")

    # Send a confirmation test message
    try:
        test_res = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={
                "chat_id": chat_id,
                "text": "🎉 *Telegram Uploader Connected Successfully!*\nYou are all set to upload files directly here.",
                "parse_mode": "Markdown",
            },
            timeout=10,
        )
        if test_res.status_code == 200:
            print("📬 Sent confirmation message to your Telegram chat!")
    except Exception as e:
        print(f"Notice: Could not send test message: {e}")

    print("\n✨ Setup complete! You can now run:")
    print("   python3 uploader.py")
    return True


def collect_files(target_dir, recursive=True, include_ext=None, exclude_ext=None):
    target_path = Path(target_dir).resolve()
    if not target_path.exists():
        print(f"❌ Error: Path does not exist: {target_path}")
        return []

    if target_path.is_file():
        return [target_path]

    found_files = []
    pattern = "**/*" if recursive else "*"
    for p in target_path.glob(pattern):
        if not p.is_file():
            continue

        # Skip ignored directories
        parts = p.relative_to(target_path).parts
        if any(part in DEFAULT_IGNORED_DIRS for part in parts[:-1]):
            continue

        # Skip ignored files
        if p.name in DEFAULT_IGNORED_FILES:
            continue

        # Extension filters
        ext = p.suffix.lower()
        if include_ext and ext not in include_ext:
            continue
        if exclude_ext and ext in exclude_ext:
            continue

        found_files.append(p)

    return sorted(found_files, key=lambda f: f.name.lower())


def split_file(file_path, chunk_size=45 * 1024 * 1024):
    """Splits a large file into multiple parts."""
    parts = []
    file_size = file_path.stat().st_size
    num_parts = (file_size + chunk_size - 1) // chunk_size
    print(f"📦 Splitting {file_path.name} ({format_size(file_size)}) into {num_parts} parts...")

    with open(file_path, "rb") as f:
        part_num = 1
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            part_filename = file_path.parent / f"{file_path.name}.part{part_num:03d}"
            with open(part_filename, "wb") as pf:
                pf.write(chunk)
            parts.append(part_filename)
            part_num += 1
    return parts


def upload_single_file(token, chat_id, file_path, caption=None, max_retries=5):
    file_size = file_path.stat().st_size
    url = f"https://api.telegram.org/bot{token}/sendDocument"

    for attempt in range(1, max_retries + 1):
        try:
            with open(file_path, "rb") as f:
                if tqdm and MultipartEncoder and MultipartEncoderMonitor:
                    with tqdm(
                        total=file_size,
                        unit="B",
                        unit_scale=True,
                        unit_divisor=1024,
                        desc=f"Uploading {file_path.name[:25]}",
                        leave=False,
                    ) as pbar:
                        encoder = MultipartEncoder(
                            fields={
                                "chat_id": str(chat_id),
                                "caption": caption or f"📄 {file_path.name} ({format_size(file_size)})",
                                "document": (file_path.name, f, "application/octet-stream"),
                            }
                        )
                        monitor = MultipartEncoderMonitor(
                            encoder, lambda m: pbar.update(m.bytes_read - pbar.n)
                        )
                        headers = {"Content-Type": monitor.content_type}
                        response = requests.post(url, data=monitor, headers=headers, timeout=300)
                else:
                    # Fallback simple upload
                    files = {"document": (file_path.name, f)}
                    data = {
                        "chat_id": str(chat_id),
                        "caption": caption or f"📄 {file_path.name} ({format_size(file_size)})",
                    }
                    response = requests.post(url, data=data, files=files, timeout=300)

            res_json = response.json()
            if response.status_code == 200 and res_json.get("ok"):
                return True, res_json.get("result", {}).get("message_id")

            # Check for Rate Limit (HTTP 429)
            if response.status_code == 429:
                retry_after = res_json.get("parameters", {}).get("retry_after", 5)
                print(f"\n⏳ Telegram rate limit reached. Waiting {retry_after}s before retry...")
                time.sleep(retry_after + 1)
                continue

            error_desc = res_json.get("description", response.text)
            print(f"\n❌ Telegram API error for {file_path.name}: {error_desc}")
            return False, error_desc

        except requests.exceptions.RequestException as e:
            if attempt < max_retries:
                wait_time = attempt * 3
                print(f"\n⚠️ Network issue ({e}). Retrying in {wait_time}s ({attempt}/{max_retries})...")
                time.sleep(wait_time)
            else:
                return False, str(e)

    return False, "Max retries reached"


def main():
    parser = argparse.ArgumentParser(description="Upload files/folders to Telegram")
    parser.add_argument("--setup", action="store_true", help="Run interactive setup wizard for Bot Token & Chat ID")
    parser.add_argument("--dir", "-d", default=".", help="Directory or file path to upload (default: current directory)")
    parser.add_argument("--token", "-t", help="Telegram Bot Token (or set in .env)")
    parser.add_argument("--chat-id", "-c", help="Telegram Chat ID (or set in .env)")
    parser.add_argument("--dry-run", action="store_true", help="List files without uploading")
    parser.add_argument("--force", "-f", action="store_true", help="Re-upload files even if already in history")
    parser.add_argument("--split", action="store_true", help="Automatically split files > 50MB into 45MB parts")
    parser.add_argument("--no-recursive", action="store_true", help="Do not search subdirectories recursively")
    parser.add_argument("--ext", help="Comma-separated extensions to include (e.g. .pdf,.png,.zip)")
    parser.add_argument("--caption-prefix", default="", help="Optional prefix added to each file caption")

    args = parser.parse_args()

    if args.setup:
        run_setup()
        return

    token, chat_id = load_credentials()
    token = args.token or token
    chat_id = args.chat_id or chat_id

    # If missing credentials, prompt to run setup
    if not token or not chat_id:
        print("⚠️ Telegram credentials not found!")
        print("Run the setup wizard first by typing:")
        print("   python3 uploader.py --setup")
        print("\nOr provide them via arguments:")
        print("   python3 uploader.py --token <TOKEN> --chat-id <ID>")
        return

    include_ext = [e.strip().lower() if e.startswith(".") else f".{e.strip().lower()}" for e in args.ext.split(",")] if args.ext else None

    target_path = Path(args.dir).resolve()
    print(f"📁 Scanning target: {target_path}")
    files = collect_files(target_path, recursive=not args.no_recursive, include_ext=include_ext)

    if not files:
        print("⚠️ No eligible files found to upload.")
        return

    total_size = sum(f.stat().st_size for f in files)
    print(f"🔎 Found {len(files)} file(s) total ({format_size(total_size)})")

    oversized = [f for f in files if f.stat().st_size > MAX_BOT_FILE_SIZE]
    if oversized:
        print(f"\n⚠️ Warning: {len(oversized)} file(s) exceed Telegram Bot API limit of 50 MB:")
        for of in oversized:
            print(f"   - {of.name} ({format_size(of.stat().st_size)})")
        if not args.split:
            print("💡 Tip: Use `--split` to automatically split large files into parts, e.g.:")
            print("   python3 uploader.py --split")
            print("Otherwise oversized files will be skipped.\n")

    if args.dry_run:
        print("\n📋 Dry Run Mode (No files will be uploaded):")
        for idx, f in enumerate(files, 1):
            status = "⚠️ OVERSIZED (>50MB)" if f.stat().st_size > MAX_BOT_FILE_SIZE else "OK"
            print(f" [{idx:03d}] {f.name} ({format_size(f.stat().st_size)}) - {status}")
        return

    history = load_history()
    uploaded_count = 0
    skipped_count = 0
    failed_count = 0

    print(f"\n🚀 Starting upload to Chat ID: {chat_id}")
    print("-" * 60)

    files_to_process = []
    for f in files:
        if f.stat().st_size > MAX_BOT_FILE_SIZE:
            if args.split:
                parts = split_file(f)
                files_to_process.extend(parts)
            else:
                print(f"⏩ Skipping {f.name} (exceeds 50 MB limit, pass --split to split)")
                skipped_count += 1
        else:
            files_to_process.append(f)

    for idx, f in enumerate(files_to_process, 1):
        rel_path = str(f.resolve())
        stat = f.stat()

        # Check history for resume
        if not args.force and rel_path in history:
            hist_item = history[rel_path]
            if hist_item.get("size") == stat.st_size and hist_item.get("mtime") == stat.st_mtime:
                print(f"[{idx}/{len(files_to_process)}] ⏩ Already uploaded: {f.name}")
                skipped_count += 1
                continue

        caption = f"{args.caption_prefix}📄 {f.name} ({format_size(stat.st_size)})".strip()
        print(f"[{idx}/{len(files_to_process)}] Uploading: {f.name} ({format_size(stat.st_size)})")

        success, result = upload_single_file(token, chat_id, f, caption=caption)
        if success:
            history[rel_path] = {
                "name": f.name,
                "size": stat.st_size,
                "mtime": stat.st_mtime,
                "message_id": result,
                "uploaded_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            save_history(history)
            uploaded_count += 1
            print(f"     ✅ Uploaded successfully (Message ID: {result})")
            # Brief pause to respect Telegram recommendations
            time.sleep(0.5)
        else:
            print(f"     ❌ Failed: {result}")
            failed_count += 1

    print("-" * 60)
    print(f"🏁 Upload Summary:")
    print(f"   ✅ Uploaded: {uploaded_count}")
    print(f"   ⏩ Skipped:  {skipped_count}")
    print(f"   ❌ Failed:   {failed_count}")
    print("=" * 60)


if __name__ == "__main__":
    main()
