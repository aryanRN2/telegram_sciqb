#!/usr/bin/env python3
"""
Bot-Based PYQ & Notes Uploader for Telegram (@sciqb)
Features:
1. Uses your Telegram Bot (@Macstoragebot) - No API ID/Hash or phone login needed!
2. Automatically extracts all ZIP files, deletes the ZIPs immediately.
3. Uploads every individual PDF, image, and document with subject/folder captions.
4. Deletes each file from SSD immediately after upload and cleans up empty folders.
5. Handles Telegram rate limits (429) automatically with intelligent backoff.
6. Guard against SSD sleep/disconnections: pauses and resumes seamlessly.
7. Saves upload progress in bot_history.json so it never duplicates.
"""

import os
import sys
import time
import json
import zipfile
import requests
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parent / ".env"
HISTORY_FILE = Path(__file__).resolve().parent / "bot_history.json"
LOG_FILE = Path(__file__).resolve().parent / "upload.log"
TARGET_CHANNEL = "@sciqb"

# Study folders on your SSD (excludes VMware_Windows)
SSD_ROOT = Path("/Volumes/Aryan SSD 256GB")
EXCLUDED_NAMES = {
    "VMware_Windows",
    ".Spotlight-V100",
    ".Trashes",
    ".fseventsd",
    ".DS_Store",
    "Thumbs.db",
    "desktop.ini",
}


def log(msg, to_file=True):
    print(msg, flush=True)
    if to_file:
        try:
            with open(LOG_FILE, "a", encoding="utf-8") as lf:
                lf.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")
        except Exception:
            pass


def load_token():
    token = None
    if ENV_FILE.exists():
        with open(ENV_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("TELEGRAM_BOT_TOKEN="):
                    token = line.split("=", 1)[1].strip().strip("'\"")
    return token or os.getenv("TELEGRAM_BOT_TOKEN")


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


def wait_for_ssd():
    """Waits if the external SSD temporarily disconnects or sleeps."""
    if not SSD_ROOT.exists():
        log("⚠️ SSD not detected! Waiting for reconnection...", to_file=True)
        while not SSD_ROOT.exists():
            time.sleep(3)
        log("✅ SSD reconnected. Resuming...", to_file=True)


def check_bot_admin(token, channel_username):
    url = f"https://api.telegram.org/bot{token}/getChat"
    try:
        res = requests.get(url, params={"chat_id": channel_username}, timeout=10).json()
        if not res.get("ok"):
            return False, f"Cannot reach channel {channel_username}: {res.get('description')}"
    except Exception as e:
        return False, f"Network error checking channel: {e}"

    action_url = f"https://api.telegram.org/bot{token}/sendChatAction"
    try:
        res = requests.post(action_url, data={"chat_id": channel_username, "action": "typing"}, timeout=10).json()
        if res.get("ok"):
            return True, "Bot has admin posting permissions!"
        else:
            return False, res.get("description", "Bot is not an admin with Post Messages permission")
    except Exception as e:
        return False, f"Network error checking permissions: {e}"


def get_target_roots():
    wait_for_ssd()
    roots = []
    if not SSD_ROOT.exists():
        return roots
    try:
        for item in SSD_ROOT.iterdir():
            if item.name not in EXCLUDED_NAMES and not item.name.startswith("."):
                roots.append(item)
    except Exception as e:
        log(f"⚠️ Error reading SSD root: {e}")
    return sorted(roots, key=lambda x: str(x).lower())


def extract_all_zips():
    """
    Recursively scans and extracts all .zip archives in-place,
    skipping __MACOSX metadata, and deletes the zip files to free SSD space.
    """
    total_zips_extracted = 0

    while True:
        wait_for_ssd()
        zip_files = []
        for root in get_target_roots():
            if root.is_file() and root.suffix.lower() == ".zip":
                zip_files.append(root)
            elif root.is_dir():
                try:
                    for f in root.rglob("*.zip"):
                        if f.is_file() and not f.name.startswith("._") and "__MACOSX" not in f.parts:
                            zip_files.append(f)
                except Exception:
                    pass

        if not zip_files:
            break

        log(f"📦 Found {len(zip_files)} zip file(s) to extract...")
        for zf in zip_files:
            wait_for_ssd()
            extract_dir = zf.parent / zf.stem
            extract_dir.mkdir(parents=True, exist_ok=True)
            log(f"  📂 Extracting: {zf.name} ({format_size(zf.stat().st_size)}) -> {extract_dir.name}/")
            try:
                with zipfile.ZipFile(zf, "r") as z:
                    for member in z.infolist():
                        if member.filename.startswith("__MACOSX/") or "/__MACOSX/" in member.filename:
                            continue
                        if Path(member.filename).name.startswith("._"):
                            continue
                        z.extract(member, extract_dir)
                zf.unlink()
                log(f"     🗑️ Deleted zip file from SSD: {zf.name}")
                total_zips_extracted += 1
            except Exception as e:
                log(f"     ❌ Error extracting {zf.name}: {e}")

    return total_zips_extracted


def collect_uploadable_files():
    wait_for_ssd()
    files = []
    for root in get_target_roots():
        if root.is_file():
            if root.name not in EXCLUDED_NAMES and not root.name.startswith("._") and root.suffix.lower() != ".zip":
                files.append(root)
        elif root.is_dir():
            try:
                for f in root.rglob("*"):
                    if not f.is_file():
                        continue
                    if f.name in EXCLUDED_NAMES or f.name.startswith("._") or f.suffix.lower() == ".zip":
                        continue
                    if "__MACOSX" in f.parts:
                        try:
                            f.unlink()
                        except Exception:
                            pass
                        continue
                    files.append(f)
            except Exception as e:
                log(f"⚠️ Error scanning dir {root.name}: {e}")
    return sorted(files, key=lambda x: str(x))


def upload_single_file(token, channel, file_path, caption):
    url = f"https://api.telegram.org/bot{token}/sendDocument"
    retries = 5
    for attempt in range(1, retries + 1):
        try:
            wait_for_ssd()
            with open(file_path, "rb") as f:
                data = {"chat_id": channel, "caption": caption[:1024]}
                files = {"document": (file_path.name, f)}
                res = requests.post(url, data=data, files=files, timeout=120).json()

            if res.get("ok"):
                return True, res["result"]["message_id"]

            err_code = res.get("error_code")
            desc = res.get("description", "")

            # Rate limit handling (HTTP 429)
            if err_code == 429:
                retry_after = res.get("parameters", {}).get("retry_after", 10)
                log(f"\n   ⏳ Rate limited by Telegram. Waiting {retry_after}s...")
                time.sleep(retry_after + 1)
                continue

            log(f"\n   ⚠️ Attempt {attempt}/{retries} Telegram error: {desc}")
            time.sleep(attempt * 2)

        except Exception as net_err:
            log(f"\n   ⚠️ Attempt {attempt}/{retries} Network exception: {net_err}")
            time.sleep(attempt * 3)

    return False, "Exceeded retry limit"


def prune_empty_dirs(directory, base_root):
    curr = directory
    while curr != base_root and curr != curr.parent:
        try:
            if curr.exists() and not any(curr.iterdir()):
                curr.rmdir()
                curr = curr.parent
            else:
                break
        except Exception:
            break


def main():
    token = load_token()
    if not token:
        log("❌ Error: TELEGRAM_BOT_TOKEN not found in .env")
        sys.exit(1)

    log("=" * 65)
    log("🤖 Telegram Bot Upload & Clean Service")
    log(f"🎯 Target Channel: {TARGET_CHANNEL}")
    log(f"💾 SSD Root:       {SSD_ROOT}")
    log("=" * 65)

    wait_for_ssd()

    # 1. Check Bot Admin Status
    log("🔍 Checking bot permissions in channel...")
    is_admin, status_msg = check_bot_admin(token, TARGET_CHANNEL)
    if not is_admin:
        log(f"❌ Bot Permission Error: {status_msg}")
        log("\n👉 Please add @Macstoragebot as an Administrator to @sciqb with Post Messages permission.")
        sys.exit(1)

    log("✅ Bot confirmed as Administrator with Post Messages permission!\n")

    # 2. Extract any remaining ZIP files first and delete the .zips
    log("📦 Step 1: Scanning for ZIP files and extracting notes...")
    zips_extracted = extract_all_zips()
    if zips_extracted > 0:
        log(f"✅ Extracted and removed {zips_extracted} zip archive(s) from SSD.\n")
    else:
        log("✅ No zip archives remaining (all already extracted).\n")

    history = load_history()
    uploaded_total = 0
    freed_total = 0

    # Continuous loop until all study files on the SSD are uploaded and cleaned
    while True:
        wait_for_ssd()
        files = collect_uploadable_files()
        pending_files = [f for f in files if str(f.resolve()) not in history]

        # Clean any files that are already in history but still lingering on SSD
        for f in files:
            f_str = str(f.resolve())
            if f_str in history:
                try:
                    sz = f.stat().st_size
                    f.unlink()
                    prune_empty_dirs(f.parent, SSD_ROOT)
                    freed_total += sz
                    log(f"⏩ Cleaned already-uploaded file: {f.name}")
                except Exception:
                    pass

        if not pending_files:
            log("🎉 All eligible files uploaded and SSD study folders are completely cleaned up!")
            break

        total_files = len(pending_files)
        total_bytes = sum(f.stat().st_size for f in pending_files)
        log(f"\n📋 Batch ready: {total_files} file(s) ({format_size(total_bytes)}) to upload.")

        batch_uploaded = 0
        batch_failed = 0

        for idx, f in enumerate(pending_files, 1):
            wait_for_ssd()
            if not f.exists():
                continue

            file_path_str = str(f.resolve())
            try:
                stat = f.stat()
                if stat.st_size == 0:
                    f.unlink()
                    prune_empty_dirs(f.parent, SSD_ROOT)
                    log(f"[{idx}/{total_files}] 🗑️ Removed 0-byte empty file: {f.name}")
                    continue
            except Exception:
                continue

            # Build clean caption from relative folder path
            try:
                rel = f.relative_to(SSD_ROOT)
                parts = rel.parts[:-1]
                folder_tag = " / ".join(parts) if parts else "Notes"
                caption = f"📄 {f.name}\n📁 {folder_tag}"
            except Exception:
                caption = f"📄 {f.name}"

            log(f"[{idx}/{total_files}] Uploading: {f.name} ({format_size(stat.st_size)})...", to_file=False)

            success, result = upload_single_file(token, TARGET_CHANNEL, f, caption)
            if success:
                history[file_path_str] = {
                    "name": f.name,
                    "size": stat.st_size,
                    "message_id": result,
                    "uploaded_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                }
                save_history(history)
                batch_uploaded += 1
                uploaded_total += 1
                freed_total += stat.st_size

                # Delete file from SSD immediately
                try:
                    f.unlink()
                    prune_empty_dirs(f.parent, SSD_ROOT)
                    log(f"[{idx}/{total_files}] ✅ Uploaded & Removed: {f.name} (Total Freed: {format_size(freed_total)})")
                except Exception as del_err:
                    log(f"[{idx}/{total_files}] ✅ Uploaded: {f.name} (⚠️ Remove failed: {del_err})")

                # Respect Telegram rate limits (~20 msgs/min in channels)
                time.sleep(3.0)
            else:
                log(f"[{idx}/{total_files}] ❌ Failed: {f.name} ({result})")
                batch_failed += 1

        log(f"Batch completed: {batch_uploaded} uploaded, {batch_failed} failed.")

    log("\n" + "=" * 65)
    log("🏁 All Uploads & Cleanups Finished!")
    log(f"   ✅ Total Uploaded:  {uploaded_total}")
    log(f"   💾 Total Freed:     {format_size(freed_total)}")
    log("=" * 65)


if __name__ == "__main__":
    main()














