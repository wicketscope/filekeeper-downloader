#!/usr/bin/env python3
"""
FileKeeper.net bulk downloader
"""

import sys
import os
import re
import html
import time
import shutil
import zipfile
import tempfile
import platform
import subprocess
from pathlib import Path
from urllib.parse import urljoin, urlparse

# ------------------------------------------------------------------
# 0) requests auto-install
# ------------------------------------------------------------------
def _pip_install(pkg):
    subprocess.check_call([sys.executable, "-m", "pip", "install", "--upgrade", pkg])

try:
    import requests
except ImportError:
    print("[*] requests install ho raha hai...")
    _pip_install("requests")
    import requests

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

# ------------------------------------------------------------------
# 1) Path helper (quotes strip)
# ------------------------------------------------------------------
def clean_path(raw):
    s = (raw or "").strip()
    while len(s) >= 2 and s[0] == s[-1] and s[0] in ('"', "'"):
        s = s[1:-1].strip()
    return s

# ------------------------------------------------------------------
# 2) aria2 ensure (Windows / Termux / Linux)
# ------------------------------------------------------------------
def is_termux():
    return "com.termux" in os.environ.get("PREFIX", "")

def _find_aria2_in(base):
    if not base.exists():
        return None
    names = ["aria2c.exe", "aria2c"]
    for p in base.rglob("*"):
        if p.is_file() and p.name.lower() in names:
            return p
    return None

def ensure_aria2():
    path = shutil.which("aria2c")
    if path:
        return path

    local_base = Path(__file__).resolve().parent / "aria2_bin"
    found = _find_aria2_in(local_base)
    if found:
        return str(found)

    if is_termux():
        print("[*] Termux: aria2 install ho raha hai (pkg)...")
        try:
            subprocess.check_call(["pkg", "update", "-y"])
        except Exception:
            pass
        subprocess.check_call(["pkg", "install", "-y", "aria2"])
        path = shutil.which("aria2c")
        if path:
            return path
        raise RuntimeError("aria2c Termux me install nahi ho saka.")

    if platform.system() == "Windows":
        return _install_aria2_windows(local_base)

    for mgr, cmd in [
        ("apt-get", ["apt-get", "install", "-y", "aria2"]),
        ("dnf",     ["dnf", "install", "-y", "aria2"]),
        ("pacman",  ["pacman", "-S", "--noconfirm", "aria2"]),
    ]:
        if shutil.which(mgr):
            print(f"[*] {mgr} se aria2 install ho raha hai...")
            subprocess.check_call(cmd)
            path = shutil.which("aria2c")
            if path:
                return path

    raise RuntimeError("aria2c install nahi ho saka. Manually install karein.")

def _install_aria2_windows(base):
    found = _find_aria2_in(base)
    if found:
        return str(found)

    print("[*] Windows: portable aria2 download ho raha hai...")
    url = (
        "https://github.com/aria2/aria2/releases/download/"
        "release-1.37.0/aria2-1.37.0-win-64bit-build1.zip"
    )
    tmp = Path(tempfile.gettempdir()) / "aria2_win.zip"
    import urllib.request
    urllib.request.urlretrieve(url, tmp)

    base.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(tmp) as z:
        z.extractall(base)

    found = _find_aria2_in(base)
    if not found:
        raise RuntimeError("aria2c.exe zip me nahi mila.")

    target = base / "aria2c.exe"
    if found.resolve() != target.resolve():
        shutil.copy2(found, target)
        return str(target)
    return str(found)

# ------------------------------------------------------------------
# 3) FileKeeper resolver (plain HTTP)
# ------------------------------------------------------------------
def parse_countdown(page_html):
    m = re.search(
        r'<[a-z]+\s[^>]*\bid="download-countdown"[^>]*>',
        page_html,
        re.IGNORECASE,
    )
    if not m:
        return {}
    return {
        name.lower(): html.unescape(value)
        for name, value in re.findall(r'\bdata-([\w-]+)="([^"]*)"', m.group(0))
    }

def resolve_filekeeper_link(link):
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})

    print(f"[*] Page khol rahe hain: {link}")
    resp = session.get(link, timeout=30)
    resp.raise_for_status()
    page_url = resp.url
    info = parse_countdown(resp.text)

    if not info.get("code"):
        raise RuntimeError("Download button nahi mila (file remove ho sakti hai).")
    if info.get("has-captcha") == "true":
        raise RuntimeError("CAPTCHA maang raha hai – handle nahi karta.")
    if info.get("has-password") == "true":
        raise RuntimeError("Password-protected file.")

    countdown = int(info.get("countdown") or 0)
    if countdown > 0:
        print(f"[*] Countdown {countdown}s ka wait...")
        time.sleep(countdown + 1)

    form_data = {
        "op": "download2",
        "id": info["code"],
        "rand": info.get("rand", ""),
        "referer": info.get("referer", ""),
        "method_free": info.get("method") or "Free download",
        "down_direct": "1",
    }
    print("[*] Form POST (op=download2)...")
    poster = session.post(
        page_url,
        data=form_data,
        headers={"Referer": page_url},
        allow_redirects=False,
        timeout=30,
    )

    if poster.status_code in (301, 302, 303, 307, 308):
        loc = poster.headers.get("Location")
        if loc:
            direct = urljoin(page_url, loc)
            print(f"[✓] Direct link mila (host: {urlparse(direct).netloc})")
            return direct

    raise RuntimeError(f"Direct link nahi mila (HTTP {poster.status_code}).")

# ------------------------------------------------------------------
# 4) Remote file info
# ------------------------------------------------------------------
def _parse_headers(resp):
    cd = resp.headers.get("content-disposition", "")
    filename = None
    if "filename=" in cd:
        filename = cd.split("filename=")[-1].strip('"\' ')
    if not filename:
        m = re.search(r"filename\*\s*=\s*[^']*'[^']*'(.+)", cd)
        if m:
            filename = requests.utils.unquote(m.group(1))
    if not filename:
        filename = urlparse(resp.url).path.split("/")[-1] or "download"

    size = None
    cl = resp.headers.get("content-length")
    if cl and cl.isdigit():
        size = int(cl)
    cr = resp.headers.get("content-range", "")
    m = re.search(r"/(\d+)$", cr)
    if m:
        size = int(m.group(1))

    return {
        "filename": filename,
        "size": size,
        "content_type": resp.headers.get("content-type", "unknown"),
        "host": urlparse(resp.url).netloc,
    }

def get_remote_file_info(url):
    headers = {"User-Agent": USER_AGENT, "Referer": "https://filekeeper.net/"}
    try:
        r = requests.head(url, headers=headers, allow_redirects=True, timeout=20)
        if r.status_code == 200:
            info = _parse_headers(r)
            if info["size"] is not None:
                return info
    except Exception:
        pass
    try:
        r = requests.get(
            url,
            headers={**headers, "Range": "bytes=0-0"},
            stream=True, allow_redirects=True, timeout=20,
        )
        info = _parse_headers(r); r.close(); return info
    except Exception:
        pass
    r = requests.get(url, headers=headers, stream=True, allow_redirects=True, timeout=20)
    info = _parse_headers(r); r.close(); return info

def human_size(n):
    if n is None:
        return "unknown"
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if n < 1024:
            return f"{n:.2f} {unit}" if unit != "B" else f"{n} B"
        n /= 1024
    return f"{n:.2f} PB"

# ------------------------------------------------------------------
# 5) Info log
# ------------------------------------------------------------------
def log_info(info_file, original_url, info, attempt, status):
    with open(info_file, "a", encoding="utf-8") as f:
        f.write("\n" + "=" * 60 + "\n")
        f.write(f"Time: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"Original URL: {original_url}\n")
        f.write(f"Filename: {info.get('filename', 'N/A')}\n")
        f.write(f"Size: {info.get('size')} bytes ({human_size(info.get('size'))})\n")
        f.write(f"Content-Type: {info.get('content_type', 'N/A')}\n")
        f.write(f"Host: {info.get('host', 'N/A')}\n")
        f.write(f"Attempt: {attempt}\n")
        f.write(f"Status: {status}\n")

# ------------------------------------------------------------------
# 6) aria2 runner  (file-allocation=none → no sparse preallocation)
# ------------------------------------------------------------------
def run_aria2(aria2c, direct_url, filename, download_dir):
    cmd = [
        aria2c,
        "--continue=true",
        "--always-resume=true",
        "--max-tries=5",
        "--retry-wait=5",
        "--max-resume-failure-tries=0",
        "--auto-file-renaming=false",
        "--allow-overwrite=false",
        "--file-allocation=none",
        "--summary-interval=10",
        "--console-log-level=notice",
        "-d", str(download_dir),
        "-o", filename,
        direct_url,
    ]
    print("[*] aria2c start...")
    return subprocess.call(cmd)

# ------------------------------------------------------------------
# 7) process_link
# ------------------------------------------------------------------
def process_link(original_url, download_dir, info_file, aria2c):
    attempt = 0
    while True:
        attempt += 1
        print(f"\n[Attempt {attempt}] {original_url}")
        try:
            direct = resolve_filekeeper_link(original_url)
            info = get_remote_file_info(direct)
            log_info(info_file, original_url, info, attempt, "RESOLVED")

            filename = info["filename"]
            filepath = download_dir / filename
            aria2_ctrl = Path(str(filepath) + ".aria2")
            expected_size = info.get("size")

            file_exists = filepath.exists()
            ctrl_exists = aria2_ctrl.exists()
            size_matches = (
                file_exists
                and expected_size is not None
                and filepath.stat().st_size == expected_size
            )

            if ctrl_exists:
                print("[*] .aria2 control mili – aria2 resume karega (size check SKIP)...")
                if file_exists:
                    print(f"[*] On-disk: {human_size(filepath.stat().st_size)} "
                          f"– target {human_size(expected_size)}")
                rc = run_aria2(aria2c, direct, filename, download_dir)

                if rc == 0:
                    actual = filepath.stat().st_size if filepath.exists() else -1
                    if expected_size is None or actual == expected_size:
                        print(f"[✓] Download complete (resumed): {filepath}")
                        if aria2_ctrl.exists():
                            try:
                                aria2_ctrl.unlink()
                            except Exception:
                                pass
                        log_info(info_file, original_url, info, attempt, "COMPLETED_RESUMED")
                        return
                    else:
                        print(f"[!] Resume ke baad bhi size mismatch: {actual}/{expected_size}")
                        log_info(info_file, original_url, info, attempt,
                                 f"RESUME_SIZE_MISMATCH_{actual}")
                else:
                    print(f"[!] aria2 exit code {rc} – retry hoga.")
                    log_info(info_file, original_url, info, attempt, f"ARIA2_FAILED_{rc}")

            elif size_matches:
                print(f"[✓] Pehle se complete hai (koi .aria2 nahi): {filepath}")
                log_info(info_file, original_url, info, attempt, "ALREADY_COMPLETE")
                return

            else:
                print("[*] Naya download shuru...")
                if file_exists:
                    print(f"[*] Purani adhoori file ({human_size(filepath.stat().st_size)}) "
                          f"– fresh download")
                print(f"[*] File: {filename} | Size: {human_size(expected_size)}")
                rc = run_aria2(aria2c, direct, filename, download_dir)

                if rc == 0:
                    actual = filepath.stat().st_size if filepath.exists() else -1
                    if expected_size is None or actual == expected_size:
                        print(f"[✓] Download complete: {filepath}")
                        if aria2_ctrl.exists():
                            try:
                                aria2_ctrl.unlink()
                            except Exception:
                                pass
                        log_info(info_file, original_url, info, attempt, "COMPLETED")
                        return
                    else:
                        print(f"[!] Size mismatch: {actual}/{expected_size}")
                        log_info(info_file, original_url, info, attempt,
                                 f"SIZE_MISMATCH_{actual}")
                else:
                    print(f"[!] aria2 exit code {rc} – retry hoga.")
                    log_info(info_file, original_url, info, attempt, f"ARIA2_FAILED_{rc}")

        except KeyboardInterrupt:
            print("\n[!] Interrupt – .aria2 preserve. Same command se resume karein.")
            raise
        except Exception as e:
            print(f"[!] Error: {e}")
            try:
                log_info(info_file, original_url, {}, attempt, f"ERROR: {e}")
            except Exception:
                pass

        wait = min(30, 5 * attempt)
        print(f"[*] {wait}s baad usi file ko dobara try karenge...")
        time.sleep(wait)

# ------------------------------------------------------------------
# 8) main
# ------------------------------------------------------------------
def main():
    aria2c = ensure_aria2()
    print(f"[✓] aria2c ready: {aria2c}")

    if len(sys.argv) >= 2:
        links_file = Path(clean_path(sys.argv[1])).expanduser()
    else:
        raw = input("Links file path (default: links.txt): ").strip() or "links.txt"
        links_file = Path(clean_path(raw)).expanduser()

    if not links_file.exists():
        print(f"[!] File nahi mili: {links_file}")
        print("    Tip: quotes (\" \") ke baghair path dein.")
        sys.exit(1)

    links = [ln.strip() for ln in links_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if not links:
        print("[!] Koi link nahi mila.")
        sys.exit(1)
    print(f"[✓] {len(links)} links mile.")

    default_dir = str(Path.cwd() / "downloads")
    raw_dir = input(f"Download location (default: {default_dir}): ").strip() or default_dir
    download_dir = Path(clean_path(raw_dir)).expanduser().resolve()
    download_dir.mkdir(parents=True, exist_ok=True)
    print(f"[✓] Download dir: {download_dir}")

    info_file = download_dir / "download_info.txt"
    print(f"[✓] Info log: {info_file}")

    for idx, link in enumerate(links, 1):
        print("\n" + "#" * 60)
        print(f"# FILE {idx}/{len(links)}")
        print("#" * 60)
        process_link(link, download_dir, info_file, aria2c)

    print("\n[✓] Saari files complete ho gayin.")

# ------------------------------------------------------------------
# entry-point with clean Ctrl+C
# ------------------------------------------------------------------
if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[!] Interrupt mila – script ruk gayi. Same command se resume karein.")
        sys.exit(130)
