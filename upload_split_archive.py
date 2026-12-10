#!/usr/bin/env python3
"""
Upload Large Archives to Telegram by splitting them into safe <2GB parts.
Once uploaded, local parts and the original archive are removed to free disk space.
"""

import os
import sys
import time
import math
import asyncio
import subprocess
from pathlib import Path
from telethon import TelegramClient
from telethon.errors import FloodWaitError
from telethon_uploader import load_credentials, SESSION_NAME, format_size, ensure_connected

CHUNK_SIZE_MB = 1800  # 1.8 GB per chunk (safely under Telegram 2GB limit)


async def upload_part(client, target_entity, part_path, caption):
    file_size = part_path.stat().st_size
    filename = part_path.name
    retries = 5

    try:
        from tqdm import tqdm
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
    except ImportError:
        pbar = None
        def progress_callback(current, total):
            pct = (current / total * 100) if total else 0
            print(f"\r  Uploading: {pct:.1f}% ({format_size(current)} / {format_size(total)})", end="", flush=True)

    try:
        for attempt in range(1, retries + 1):
            try:
                await ensure_connected(client)
                file_handle = await client.upload_file(
                    str(part_path),
                    part_size_kb=512,
                    progress_callback=progress_callback,
                )
                if not pbar:
                    print()

                msg = await client.send_file(
                    entity=target_entity,
                    file=file_handle,
                    caption=caption,
                    force_document=True,
                )
                return True, msg.id
            except FloodWaitError as e:
                print(f"\n⏳ Telegram FloodWait: Need to wait {e.seconds}s...")
                await asyncio.sleep(e.seconds + 2)
            except Exception as e:
                if attempt < retries:
                    wait_time = attempt * 4
                    print(f"\n⚠️ Error ({e}). Reconnecting and retrying in {wait_time}s ({attempt}/{retries})...")
                    await asyncio.sleep(wait_time)
                    await ensure_connected(client)
                else:
                    return False, str(e)
        return False, "Exceeded retry limit"
    finally:
        if pbar:
            pbar.close()


async def process_archive(client, target_entity, archive_path_str, custom_prefix=None):
    archive_path = Path(archive_path_str).resolve()
    if not archive_path.exists():
        print(f"❌ Error: File not found: {archive_path}")
        return False

    orig_size = archive_path.stat().st_size
    base_name = custom_prefix or archive_path.stem
    clean_name = base_name.replace(" ", "_")

    print("\n" + "=" * 65)
    print(f"📦 Processing Archive: {archive_path.name} ({format_size(orig_size)})")
    print("=" * 65)

    split_dir = archive_path.parent / f".split_tmp_{clean_name}"
    split_dir.mkdir(exist_ok=True)
    part_prefix = str(split_dir / f"{clean_name}.part_")

    print(f"✂️ Splitting into {CHUNK_SIZE_MB} MB chunks...")
    cmd = ["split", f"-b{CHUNK_SIZE_MB}m", "-a", "2", "-d", str(archive_path), part_prefix]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        print(f"❌ Split failed: {res.stderr}")
        return False

    parts = sorted(list(split_dir.glob(f"{clean_name}.part_*")))
    total_parts = len(parts)
    print(f"✅ Created {total_parts} part(s):")
    for p in parts:
        print(f"   - {p.name} ({format_size(p.stat().st_size)})")

    restore_cmd = f"cat {clean_name}.part_* > {archive_path.name}"

    for idx, p in enumerate(parts, 1):
        caption = (
            f"📦 {archive_path.name} [Part {idx}/{total_parts}]\n"
            f"Size: {format_size(p.stat().st_size)} (Total: {format_size(orig_size)})\n"
            f"💡 To restore after downloading all parts:\n`{restore_cmd}`"
        )
        print(f"\n🚀 [{idx}/{total_parts}] Uploading: {p.name} ({format_size(p.stat().st_size)})")
        success, res = await upload_part(client, target_entity, p, caption)

        if success:
            print(f"     ✅ Uploaded successfully (Message ID: {res})")
            p.unlink()
            print(f"     🗑️ Removed temporary chunk: {p.name}")
            await asyncio.sleep(0.5)
        else:
            print(f"     ❌ Failed uploading {p.name}: {res}")
            return False

    # Cleanup temp split dir
    try:
        split_dir.rmdir()
    except Exception:
        pass

    # Delete original archive
    print(f"\n🎉 All {total_parts} parts uploaded successfully!")
    archive_path.unlink()
    print(f"🗑️ Removed original archive from disk: {archive_path.name}")
    print(f"💾 Freed up {format_size(orig_size)} on local disk!")
    return True


async def main():
    api_id_str, api_hash, env_target = load_credentials()
    if not api_id_str or not api_hash:
        print("❌ Telegram credentials not configured in .env")
        return

    client = TelegramClient(
        SESSION_NAME,
        int(api_id_str),
        api_hash,
        timeout=60,
        connection_retries=10,
        retry_delay=2,
        auto_reconnect=True,
        flood_sleep_threshold=120,
    )
    await client.start()
    me = await client.get_me()
    print(f"✅ Logged in as: {me.first_name} (@{me.username})")

    # Queue of archives to upload and remove
    archives = [
        ("/Users/aryanmaurya/Desktop/Archive.zip", "Desktop_Archive"),
        ("/Users/aryanmaurya/Downloads/Archive 2.zip", "Downloads_Archive_2"),
    ]

    for arch_path, prefix in archives:
        if Path(arch_path).exists():
            await process_archive(client, "me", arch_path, prefix)

    await client.disconnect()
    print("\n🏁 All archives processed and uploaded to Saved Messages!")


if __name__ == "__main__":
    asyncio.run(main())
