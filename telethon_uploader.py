#!/usr/bin/env python3
"""
Telegram MTProto File Uploader (Telethon)
Uploads large files (up to 2 GB / 4 GB) to Telegram using your personal account.
"""

import os
import sys
import time
import json
import asyncio
import argparse
from pathlib import Path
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

from telethon import TelegramClient
from telethon.errors import FloodWaitError

try:
    from tqdm import tqdm
except ImportError:
    tqdm = None

ENV_FILE = Path(__file__).resolve().parent / ".env"
SESSION_NAME = str(Path(__file__).resolve().parent / "telegram_user")
HISTORY_FILE = Path(__file__).resolve().parent / "telethon_history.json"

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
    "telethon_history.json",
    "upload_history.json",
    "uploader.py",
    "telethon_uploader.py",
    f"{Path(SESSION_NAME).name}.session",
    f"{Path(SESSION_NAME).name}.session-journal",
}


def load_credentials():
    load_dotenv(dotenv_path=ENV_FILE)
    api_id = os.getenv("TELEGRAM_API_ID")
    api_hash = os.getenv("TELEGRAM_API_HASH")
    target = os.getenv("TELEGRAM_TARGET", "me")
    return api_id, api_hash, target


def format_size(size_bytes):
    for unit in ["B", "KB", "MB", "GB"]:
        if size_bytes < 1024:
            return f"{size_bytes:.2f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.2f} TB"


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

        parts = p.relative_to(target_path).parts
        if any(part in DEFAULT_IGNORED_DIRS for part in parts[:-1]):
            continue

        if p.name in DEFAULT_IGNORED_FILES or p.name.endswith(".session"):
            continue

        ext = p.suffix.lower()
        if include_ext and ext not in include_ext:
            continue
        if exclude_ext and ext in exclude_ext:
            continue

        found_files.append(p)

    return sorted(found_files, key=lambda f: f.name.lower())


async def setup_credentials():
    print("=" * 65)
    print("🔑 Telegram API ID & API Hash Setup Wizard")
    print("=" * 65)
    print("\nHow to get your API ID and API Hash from Telegram:")
    print("  1. In your browser, open: https://my.telegram.org")
    print("  2. Enter your Telegram phone number (with country code, e.g. +91...)")
    print("  3. Check your Telegram app for the login confirmation code and enter it.")
    print("  4. Click on 'API development tools'.")
    print("  5. Fill in 'App title' (e.g. MyUploader) and 'Short name' (e.g. uploader).")
    print("  6. Click 'Create application'.")
    print("  7. Copy your 'api_id' (numbers) and 'api_hash' (string).\n")

    api_id_input = input("Enter your Telegram API ID: ").strip()
    api_hash_input = input("Enter your Telegram API Hash: ").strip()

    if not api_id_input or not api_hash_input:
        print("❌ Both API ID and API Hash are required.")
        return None, None

    try:
        api_id = int(api_id_input)
    except ValueError:
        print("❌ Error: API ID must be a numeric integer.")
        return None, None

    set_key(str(ENV_FILE), "TELEGRAM_API_ID", str(api_id))
    set_key(str(ENV_FILE), "TELEGRAM_API_HASH", api_hash_input)
    print(f"\n💾 Saved credentials to {ENV_FILE.name}")
    return api_id, api_hash_input


async def ensure_connected(client):
    """Ensure that the Telethon client remains connected to MTProto."""
    if not client.is_connected():
        print("\n🔄 Connection lost. Reconnecting to Telegram MTProto...")
        for attempt in range(1, 6):
            try:
                await client.connect()
                if client.is_connected():
                    print("✅ Reconnected to Telegram successfully.")
                    return True
            except Exception as err:
                print(f"⚠️ Reconnection attempt {attempt}/5 failed: {err}")
                await asyncio.sleep(attempt * 2)
        return False
    return True


async def upload_file_with_progress(client, target_entity, file_path, caption=None):
    file_size = file_path.stat().st_size
    filename = file_path.name

    retries = 5
    for attempt in range(1, retries + 1):
        if tqdm:
            pbar = tqdm(
                total=file_size,
                unit="B",
                unit_scale=True,
                unit_divisor=1024,
                desc=f"Uploading {filename[:28]}",
                leave=False,
            )
            def progress_callback(current, total):
                pbar.update(current - pbar.n)
        else:
            pbar = None
            def progress_callback(current, total):
                pct = (current / total * 100) if total else 0
                print(f"\r  Uploading: {pct:.1f}% ({format_size(current)} / {format_size(total)})", end="", flush=True)

        try:
            await ensure_connected(client)

            # Upload in 512KB chunks for maximum speed and network resilience
            file_handle = await client.upload_file(
                str(file_path),
                part_size_kb=512,
                progress_callback=progress_callback,
            )
            if not tqdm:
                print()

            msg = await client.send_file(
                entity=target_entity,
                file=file_handle,
                caption=caption or f"📄 {filename} ({format_size(file_size)})",
                force_document=True,
            )
            return True, msg.id
        except FloodWaitError as e:
            print(f"\n⏳ Telegram FloodWait: Need to wait {e.seconds}s before retrying...")
            await asyncio.sleep(e.seconds + 2)
        except Exception as e:
            if attempt < retries:
                wait_time = attempt * 4
                print(f"\n⚠️ Error ({e}). Reconnecting and retrying in {wait_time}s ({attempt}/{retries})...")
                await asyncio.sleep(wait_time)
                await ensure_connected(client)
            else:
                return False, str(e)
        finally:
            if pbar:
                pbar.close()
    return False, "Exceeded maximum retry attempts"


async def main_async():
    parser = argparse.ArgumentParser(description="Upload files to Telegram using Telethon (supports up to 2GB/4GB)")
    parser.add_argument("--setup", action="store_true", help="Set up or update API ID and API Hash")
    parser.add_argument("--dir", "-d", default=".", help="Directory or file path to upload (default: current directory)")
    parser.add_argument("--target", "-t", default=None, help="Where to send files: 'me' (Saved Messages), '@username', or chat ID (default: 'me')")
    parser.add_argument("--dry-run", action="store_true", help="List all files found and their sizes without uploading")
    parser.add_argument("--force", "-f", action="store_true", help="Re-upload files even if already recorded in history")
    parser.add_argument("--no-recursive", action="store_true", help="Do not search subdirectories recursively")
    parser.add_argument("--ext", help="Comma-separated extensions to include (e.g. .mp4,.pdf,.zip)")
    parser.add_argument("--caption-prefix", default="", help="Optional text prefix for captions")
    parser.add_argument("--delete", action="store_true", help="Permanently delete local file immediately after it is successfully uploaded")
    parser.add_argument("--trash", action="store_true", help="Move local file to macOS Trash immediately after it is successfully uploaded")

    args = parser.parse_args()

    api_id_str, api_hash, env_target = load_credentials()

    if args.setup or not api_id_str or not api_hash:
        api_id, api_hash = await setup_credentials()
        if not api_id or not api_hash:
            return
    else:
        api_id = int(api_id_str)

    target = args.target or env_target or "me"

    print("🔌 Initializing Telegram client...")
    client = TelegramClient(
        SESSION_NAME,
        api_id,
        api_hash,
        timeout=60,
        connection_retries=10,
        retry_delay=2,
        auto_reconnect=True,
        flood_sleep_threshold=120,
    )

    # client.start will prompt for phone & SMS/app code if not logged in yet
    try:
        await client.start()
    except Exception as start_err:
        print(f"\n❌ Login error: {start_err}")
        if "The key is not registered" in str(start_err) or "AuthKeyUnregistered" in str(type(start_err)):
            print("💡 Tip: The old session expired. Try deleting 'telegram_user.session' and re-running.")
        await client.disconnect()
        return

    me = await client.get_me()
    if not me:
        print("❌ Could not retrieve user profile (not logged in).")
        await client.disconnect()
        return

    phone = me.phone or "Unknown"
    first_name = me.first_name or ""
    username = f"@{me.username}" if me.username else ""
    print(f"✅ Successfully logged in as: {first_name} {username} (+{phone})")

    # Resolve destination target
    try:
        if target.lower() in ("me", "saved", "saved messages"):
            target_entity = "me"
            target_display = "Saved Messages (me)"
        else:
            target_entity = await client.get_input_entity(target)
            target_display = target
        print(f"🎯 Target Destination: {target_display}")
    except Exception as e:
        print(f"❌ Error finding target '{target}': {e}")
        await client.disconnect()
        return

    include_ext = [e.strip().lower() if e.startswith(".") else f".{e.strip().lower()}" for e in args.ext.split(",")] if args.ext else None
    target_path = Path(args.dir).resolve()
    print(f"📁 Scanning target path: {target_path}")

    files = collect_files(target_path, recursive=not args.no_recursive, include_ext=include_ext)
    if not files:
        print("⚠️ No eligible files found to upload.")
        await client.disconnect()
        return

    total_size = sum(f.stat().st_size for f in files)
    print(f"🔎 Found {len(files)} file(s) total ({format_size(total_size)})")

    if args.dry_run:
        print("\n📋 Dry Run Mode (No files will be uploaded):")
        for idx, f in enumerate(files, 1):
            print(f" [{idx:03d}] {f.name} ({format_size(f.stat().st_size)})")
        await client.disconnect()
        return

    history = load_history()
    uploaded_count = 0
    skipped_count = 0
    failed_count = 0

    print("\n" + "=" * 65)
    print(f"🚀 Starting Upload to {target_display}")
    print("=" * 65)

    for idx, f in enumerate(files, 1):
        rel_path = str(f.resolve())
        stat = f.stat()

        # Check resume history
        if not args.force and rel_path in history:
            hist_item = history[rel_path]
            if hist_item.get("size") == stat.st_size and hist_item.get("mtime") == stat.st_mtime:
                print(f"[{idx}/{len(files)}] ⏩ Already uploaded: {f.name}")
                if args.delete and f.exists():
                    try:
                        f.unlink()
                        print(f"     🗑️ Removed already-uploaded local file: {f.name}")
                    except Exception as err:
                        print(f"     ⚠️ Could not remove local file: {err}")
                skipped_count += 1
                continue

        caption = f"{args.caption_prefix}📄 {f.name} ({format_size(stat.st_size)})".strip()
        print(f"[{idx}/{len(files)}] Uploading: {f.name} ({format_size(stat.st_size)})")

        success, result = await upload_file_with_progress(client, target_entity, f, caption=caption)
        if success:
            history[rel_path] = {
                "name": f.name,
                "size": stat.st_size,
                "mtime": stat.st_mtime,
                "message_id": result,
                "target": target_display,
                "uploaded_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            save_history(history)
            uploaded_count += 1
            print(f"     ✅ Uploaded successfully (Message ID: {result})")
            if args.trash:
                try:
                    import shutil
                    trash_dir = Path(os.path.expanduser("~/.Trash"))
                    dest = trash_dir / f.name
                    counter = 1
                    while dest.exists():
                        dest = trash_dir / f"{f.stem}_{counter}{f.suffix}"
                        counter += 1
                    shutil.move(str(f), str(dest))
                    print(f"     🗑️ Moved to Trash: {f.name}")
                except Exception as trash_err:
                    print(f"     ⚠️ Could not move to Trash: {trash_err}")
            elif args.delete:
                try:
                    f.unlink()
                    print(f"     🗑️ Removed local file: {f.name}")
                except Exception as del_err:
                    print(f"     ⚠️ Could not remove local file: {del_err}")
            await asyncio.sleep(0.3)
        else:
            print(f"     ❌ Failed: {result}")
            failed_count += 1

    print("\n" + "=" * 65)
    print("🏁 Upload Summary:")
    print(f"   ✅ Uploaded: {uploaded_count}")
    print(f"   ⏩ Skipped:  {skipped_count}")
    print(f"   ❌ Failed:   {failed_count}")
    print("=" * 65)

    await client.disconnect()


def main():
    try:
        asyncio.run(main_async())
    except KeyboardInterrupt:
        print("\n\n⏹️ Upload process cancelled by user.")
        sys.exit(0)


if __name__ == "__main__":
    main()
