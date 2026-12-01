# FileKeeper Bulk Downloader

A cross-platform Python script to download multiple files from [FileKeeper.net](https://filekeeper.net) **sequentially** with **resume support** using aria2. Works on **Windows**, **Linux**, **macOS**, and **Termux (Android)**.

> No browser, no GUI – pure terminal, plain HTTP resolver.

---

## ✨ Features

- ✅ Strict sequential download (file 1 → 2 → 3 … no skipping)
- ✅ Plain `requests` FileKeeper resolver (no Chromium/Playwright)
- ✅ Resume support via aria2 `.aria2` control files
- ✅ Auto-retry until success (same file retried, next file only after completion)
- ✅ Saves file info (name, size, type, host) to `download_info.txt` – **direct link never saved**
- ✅ Auto-installs dependencies (`requests`, `aria2`) on Windows / Termux / Linux
- ✅ Fixes aria2 Windows preallocation issue (`--file-allocation=none`)
- ✅ Clean Ctrl+C exit – `.aria2` preserved for resume

---

## 📋 Requirements

- Python **3.8+**
- Internet connection
- FileKeeper.net page URLs (not direct `dlproxy` links)

---

## 🚀 Installation

### 🪟 Windows

1. Install Python from [python.org](https://www.python.org/downloads/) – **check "Add Python to PATH"**.
2. Open **Command Prompt** or **PowerShell**.
3. Clone this repo:
   ```cmd
   git clone https://github.com/YOUR_USERNAME/filekeeper-downloader.git
   cd filekeeper-downloader
   ```
4. Run:
   ```cmd
   python Downloader.py
   ```
   Script auto-installs `requests` and downloads portable `aria2c` into `aria2_bin/`.

---

### 🐧 Linux / 🍎 macOS

1. Ensure Python 3:
   ```bash
   python3 --version
   ```
2. Install pip (Debian/Ubuntu):
   ```bash
   sudo apt install python3-pip -y
   ```
3. Clone repo:
   ```bash
   git clone https://github.com/YOUR_USERNAME/filekeeper-downloader.git
   cd filekeeper-downloader
   ```
4. Run:
   ```bash
   python3 Downloader.py
   ```
   Script auto-installs `requests` and `aria2` (via apt/dnf/pacman/brew).

---

### 📱 Termux (Android)

1. Install **Termux** from [F-Droid](https://f-droid.org/packages/com.termux/).
2. Update packages:
   ```bash
   pkg update -y && pkg upgrade -y
   ```
3. Install Python + Git:
   ```bash
   pkg install python git -y
   ```
4. (Optional) Storage permission for shared storage:
   ```bash
   termux-setup-storage
   ```
5. Clone repo:
   ```bash
   git clone https://github.com/YOUR_USERNAME/filekeeper-downloader.git
   cd filekeeper-downloader
   ```
6. Run:
   ```bash
   python Downloader.py
   ```
   Script auto-installs `aria2` via `pkg install aria2`.

---

## 🧑‍💻 Usage

1. Create `links.txt` in the script directory – **one FileKeeper page URL per line**:
   ```
   https://filekeeper.net/qpz1r9twst3x/GTAV_Enhanced_--_fitgirl-repacks.site_--_.part03.rar
   https://filekeeper.net/3apz8msnm48r/GTAV_Enhanced_--_fitgirl-repacks.site_--_.part04.rar
   ...
   ```
2. Run:
   ```bash
   python Downloader.py
   ```
3. Enter **links file path** (press Enter for default `links.txt`).
4. Enter **download directory** (press Enter for `./downloads`).
5. Downloads start **one by one**. aria2 shows progress.
6. After completion, check `download_info.txt` in the download directory.

---

## 🔁 How Resume Works

| Situation | Behaviour |
|---|---|
| `.aria2` control file exists | **Resume** – size check skipped (preallocation-safe) |
| `.aria2` absent + size matches | **Skip** – already complete |
| `.aria2` absent + incomplete | **Fresh download** |
| Download completes | `.aria2` removed automatically |

`.aria2` is the **single source of truth** for “download incomplete”. File size is *never* trusted when `.aria2` is present.

---

## 📝 Info Log (`download_info.txt`)

For every attempt, the script appends:

- Timestamp
- Original FileKeeper URL
- Filename
- Size (bytes + human-readable)
- Content-Type
- Host
- Attempt number
- Status (`RESOLVED`, `COMPLETED`, `COMPLETED_RESUMED`, `ARIA2_FAILED_*`, `ERROR`, …)

> ⚠️ Direct download links are **never** saved.

---

## ⚙️ Configuration

Edit `Downloader.py` → `run_aria2()` to tweak aria2 flags:

| Flag | Default | Meaning |
|---|---|---|
| `--max-tries` | `5` | aria2 internal retries |
| `--retry-wait` | `5` | seconds between aria2 retries |
| `--file-allocation` | `none` | disables preallocation (Windows fix) |
| `--summary-interval` | `10` | progress summary interval (seconds) |

Change `USER_AGENT` at top of script if needed.

---

## 🛠 Troubleshooting

### ❌ aria2 keeps re-downloading every run

- Ensure `aria2_bin/` contains `aria2c.exe` (possibly nested).
- Script searches recursively. If still failing:
  ```cmd
  rmdir /s /q aria2_bin
  ```
  Then rerun – it will re-extract once and reuse.

### ❌ `File nahi mili` for quoted path

Quotes (`" "`) are now stripped automatically. If issue persists, use:
```cmd
python Downloader.py links.txt
```

### ❌ File shows 500 MB but only 7 MB downloaded

This was aria2 **preallocation**. Fixed with `--file-allocation=none`. Also, `.aria2` presence now forces **resume** instead of skip.

### ❌ CAPTCHA or Password

Script errors out – such files cannot be automated.

### ❌ Termux: cannot write to storage

```bash
termux-setup-storage
```
Then use `~/storage/downloads` as download directory.

---

## 📁 File Structure

```
filekeeper-downloader/
├── Downloader.py
├── README.md
├── LICENSE
├── links.txt              # you create
├── aria2_bin/             # auto-created on Windows
└── downloads/             # default
    ├── part01.rar
    ├── part02.rar
    └── download_info.txt
```

---

## ⚠️ Disclaimer

This script is for **personal use only**. Respect FileKeeper.net’s terms of service and copyright laws. The author is not responsible for any misuse.

---

## 📜 License

MIT License – see [LICENSE](LICENSE).
