# Render Deployment & Bot Operations Rules (`@sciqbbot`)

Follow these rules whenever updating, deploying, or troubleshooting the Sciqb Telegram bot (`notes_bot.py`) on Render (`https://sciqb-telegram-bot.onrender.com`).

## 1. Single Active Bot Poller (Avoid `409 Conflict`)
- Telegram `getUpdates` polling allows **only one** active instance per `TELEGRAM_BOT_TOKEN`.
- While Render (`sciqb-telegram-bot`) is live, **do NOT run `notes_bot.py` locally** on the Mac.
- Only run locally for temporary testing if the Render service is suspended; otherwise Render will log `telegram.error.Conflict: terminated by other getUpdates request`.

## 2. Health Check Server (`GET` + `HEAD`) & Keep-Alive
- Render Free Web Services require binding `0.0.0.0:$PORT` and spin down after **15 minutes** without incoming HTTP traffic.
- `notes_bot.py` must keep `_start_health_server(port)` active whenever `PORT` is set in the environment.
- `_HealthHandler` must implement **both `do_GET` and `do_HEAD`** returning `200 OK` on `/` and `/health`.
  - **Why:** UptimeRobot free HTTP(s) monitors send `HEAD` requests by default; missing `do_HEAD` causes `501 Unsupported method ('HEAD')` and false DOWN alerts.
- Keep UptimeRobot pinging `https://sciqb-telegram-bot.onrender.com/health` every 5 minutes to prevent overnight spin-downs.
- Note: A brief `502 Bad Gateway` (~30–60s) right after a `git push` is normal while Render builds and restarts the container.

## 3. Ephemeral Disk & Database Sync (`notes.db`)
- Render's container filesystem is **ephemeral** — local writes inside the container (like `user_contributions/contributions.json`) reset on redeploy or restart.
- Whenever new notes or PYQs are uploaded to the Telegram storage channel (`-1003990872077`):
  1. Run `build_database.py` to rebuild `notes.db`.
  2. Test search locally with `notes_bot.run_search_query(...)`.
  3. Commit and push `notes.db`, `course_aliases.json`, and `bot_history.json` to `https://github.com/aryanRN2/telegram_sciqb.git` (`main`) so Render redeploys with the updated database.

## 4. Dependencies & Secret Hygiene
- Any package imported at runtime by `notes_bot.py` or `check_pdf.py` (including `python-telegram-bot`, `pypdf`, `python-dotenv`, `requests`) must be declared in `requirements.txt`.
- Never commit `.env`, `*.session`, `NOTES/`, `bot_structure_replica/`, `new /`, or `user_contributions/` (keep them in `.gitignore`).
- Manage `TELEGRAM_BOT_TOKEN`, `TELEGRAM_STORAGE_CHANNEL`, and `ADMIN_CHAT_IDS` via Render Environment Variables (and `render.yaml` for non-secret defaults).

## 5. Pre-Push Verification Checklist
1. `python3 -m py_compile notes_bot.py check_pdf.py build_database.py`
2. Verify `GET /health` and `HEAD /health` return `200`.
3. Verify `notes.db` search results (`notes_bot.run_search_query`) for newly added content.
4. Push to `origin/main` and confirm `https://sciqb-telegram-bot.onrender.com/health` returns `200 OK`.
