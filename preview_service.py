"""Safe website preview: fetch metadata, favicon, optional headless screenshot."""

import re
import shutil
import subprocess
import uuid
from html import unescape
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

FETCH_TIMEOUT = 14
FETCH_MAX = 150_000


def normalize_url(url: str) -> str:
    u = (url or "").strip()
    if not u:
        return ""
    if not re.match(r"^https?://", u, re.I):
        u = "https://" + u
    return u


def extract_title(html: str) -> str:
    m = re.search(r"<title[^>]*>([^<]+)</title>", html, re.I | re.S)
    if m:
        return unescape(m.group(1).strip())[:200]
    return ""


def extract_favicon_url(html: str, base_url: str) -> str:
    patterns = [
        r'<link[^>]+rel=["\'](?:shortcut )?icon["\'][^>]+href=["\']([^"\']+)["\']',
        r'<link[^>]+href=["\']([^"\']+)["\'][^>]+rel=["\'](?:shortcut )?icon["\']',
    ]
    for pat in patterns:
        m = re.search(pat, html, re.I)
        if m:
            return urljoin(base_url, m.group(1).strip())
    parsed = urlparse(base_url)
    return f"{parsed.scheme}://{parsed.netloc}/favicon.ico"


def try_headless_screenshot(url: str, out_path: Path) -> bool:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    raw_browsers = []
    for name in ("msedge", "chrome", "chromium", "google-chrome"):
        p = shutil.which(name)
        if p:
            raw_browsers.append(p)
    win_chrome = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
    win_edge = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
    if win_chrome.is_file():
        raw_browsers.append(str(win_chrome))
    if win_edge.is_file():
        raw_browsers.append(str(win_edge))

    # Deduplicate browsers
    browsers = []
    for b in raw_browsers:
        if b not in browsers:
            browsers.append(b)

    for browser in browsers:
        try:
            proc = subprocess.run(
                [
                    browser,
                    "--headless=new",
                    "--disable-gpu",
                    "--no-sandbox",
                    "--window-size=1280,720",
                    f"--screenshot={out_path}",
                    url,
                ],
                capture_output=True,
                timeout=15,
            )
            if proc.returncode == 0 and out_path.is_file() and out_path.stat().st_size > 500:
                return True
        except (OSError, subprocess.TimeoutExpired):
            continue
    return False


def fetch_website_preview(url: str, previews_dir: Path) -> dict:
    full = normalize_url(url)
    if not full:
        return {"ok": False, "error": "Empty URL"}

    parsed = urlparse(full)
    host = parsed.netloc or parsed.path.split("/")[0]

    result = {
        "ok": False,
        "url": full,
        "host": host,
        "title": "",
        "favicon_url": f"https://www.google.com/s2/favicons?domain={host}&sz=64",
        "reachable": False,
        "preview_mode": "none",
        "screenshot_url": "",
        "iframe_url": full,
        "status_code": 0,
        "preview_id": uuid.uuid4().hex[:12],
    }

    try:
        req = Request(
            full,
            headers={
                "User-Agent": "Mozilla/5.0 (compatible; ThreatScanner-Edu/1.0; +preview)",
                "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
            },
            method="GET",
        )
        import ssl
        ctx = ssl._create_unverified_context()
        with urlopen(req, timeout=FETCH_TIMEOUT, context=ctx) as resp:
            raw = resp.read(FETCH_MAX)
            result["status_code"] = getattr(resp, "status", 200) or 200
            final_url = resp.geturl() or full
            result["iframe_url"] = final_url
        html = raw.decode("utf-8", errors="replace")
        result["reachable"] = True
        result["title"] = extract_title(html) or host
        result["favicon_url"] = extract_favicon_url(html, final_url)
    except URLError as e:
        result["error"] = str(e.reason if hasattr(e, "reason") else e)
        result["preview_mode"] = "unreachable"
        return result
    except OSError as e:
        result["error"] = str(e)
        result["preview_mode"] = "unreachable"
        return result

    previews_dir.mkdir(parents=True, exist_ok=True)
    shot = previews_dir / f"{result['preview_id']}.png"
    if try_headless_screenshot(full, shot):
        result["preview_mode"] = "screenshot"
        result["screenshot_url"] = f"/api/previews/{result['preview_id']}.png"
        result["ok"] = True
    else:
        result["preview_mode"] = "iframe"
        result["ok"] = True

    return result
