# Telegram File Uploader (Telethon MTProto)

Upload large files (up to **2 GB** or **4 GB** with Telegram Premium) directly to Telegram using your personal Telegram account and the Telethon library.

---

## 🚀 Quick Setup (Only Once)

### Step 1: Get your API ID and API Hash from Telegram

1. Open **[my.telegram.org](https://my.telegram.org)** in your web browser.
2. Enter your phone number with the country code (e.g. `+919876543210`).
3. Telegram will send a login confirmation code to your Telegram app. Enter the code and click **Sign In**.
4. Click on **"API development tools"**.
5. Fill in the short form:
   - **App title**: `MyFileUploader` (or any name)
   - **Short name**: `uploader`
   - URL & Platform can be left default or blank.
6. Click **Create application**.
7. You will see:
   - **`api_id`**: A number (e.g. `12345678`)
   - **`api_hash`**: A string of letters & numbers (e.g. `a1b2c3d4e5f6...`)

---

### Step 2: Run Setup & Login

Open your terminal in this directory and run:

```bash
python3 telethon_uploader.py --setup
```

- Enter your `API ID` and `API Hash` when prompted (saved to `.env` automatically).
- Enter your phone number and the Telegram verification code.
- A session file `telegram_user.session` is saved locally. **You will never have to re-enter your code again!**

---

## 📤 Usage Examples

### 1. Upload All Files in Current Directory to Saved Messages
```bash
python3 telethon_uploader.py
```
*(Default target is `"me"` / **Saved Messages**)*

### 2. Upload All Files from a Specific Folder
```bash
python3 telethon_uploader.py --dir "/path/to/your/folder"
```

### 3. Upload to a Specific Channel or User
```bash
python3 telethon_uploader.py --target "@my_channel_username"
```
or to a friend / group:
```bash
python3 telethon_uploader.py --target "@username"
```

### 4. Upload Only Certain File Types (e.g. Videos, PDFs, or ZIPs)
```bash
python3 telethon_uploader.py --dir "/path/to/folder" --ext ".mp4,.mkv,.zip,.pdf"
```

### 5. Dry Run (Preview Files Without Uploading)
```bash
python3 telethon_uploader.py --dir "/path/to/folder" --dry-run
```

### 6. Force Re-upload (Ignore History)
```bash
python3 telethon_uploader.py --force
```

---

## 💡 Features
- **Supports Large Files**: Up to 2 GB per file (4 GB if you have Telegram Premium).
- **Fast Encryption**: Uses native `cryptg` acceleration for high-speed uploads.
- **Resume Support**: Remembers uploaded files in `telethon_history.json` so you never re-upload duplicates.
- **Live Progress Bar**: Shows upload speed (MB/s), elapsed time, ETA, and progress percentage.
- **Automatic FloodWait Handling**: Safely pauses and resumes if Telegram asks to wait.
