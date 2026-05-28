"""
Flask bridge: dashboard + website preview + uploads + C engine (threat.exe).
All threat detection runs in C only.
"""

import json
import base64
import os
import re
import subprocess
import sys
import uuid
from datetime import datetime
from pathlib import Path
from urllib.error import URLError
from urllib.parse import quote_plus, urlencode, urlparse
from urllib.request import Request, urlopen

from flask import Flask, abort, jsonify, request, send_from_directory
from werkzeug.utils import secure_filename
from dotenv import load_dotenv

load_dotenv()

from preview_service import fetch_website_preview, normalize_url
from realtime_intel import realtime_site_analysis
from upload_store import add_upload, clear_all, delete_upload, get_upload, load_registry

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
UPLOADS = DATA / "uploads"
PREVIEWS = DATA / "previews"
WEBSITE = ROOT / "website"
INPUT_FILE = DATA / "input_request.txt"
ANALYSIS_FILE = DATA / "analysis_result.json"
PERF_FILE = DATA / "performance.json"
LOGS_FILE = DATA / "logs.csv"
SEARCH_HISTORY_FILE = DATA / "search_history.json"
FETCHED_HTML = DATA / "fetched_content.txt"
FOLDER_RESULT = DATA / "folder_result.json"
PROGRESS_FILE = DATA / "scan_progress.json"
MANIFEST_FILE = DATA / "folder_manifest.txt"
ENGINE = ROOT / ("threat.exe" if sys.platform == "win32" else "threat")

ALLOWED = {
    ".txt", ".log", ".csv", ".html", ".htm", ".php", ".js", ".json", ".xml",
    ".pdf", ".doc", ".docx",
}

FETCH_MAX_BYTES = 120_000
FETCH_TIMEOUT = 12
VT_API = "https://www.virustotal.com/api/v3"

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024 * 1024


def is_plain_http_url(url: str) -> bool:
    return urlparse((url or "").strip()).scheme.lower() == "http"


def apply_http_unsafe_policy(analysis: dict, url: str, realtime: dict | None) -> None:
    if not is_plain_http_url(url):
        return

    message = "HTTP website is not encrypted. Traffic is sent in plain text."

    findings = analysis.setdefault("heuristic_findings", [])
    if not any(f.get("category") == "Insecure HTTP" for f in findings if isinstance(f, dict)):
        findings.insert(0, {"category": "Insecure HTTP", "message": message})

    if realtime is not None:
        reasons = realtime.setdefault("reasons", [])
        if message not in reasons:
            reasons.insert(0, message)



def append_search_history(analysis: dict, url: str, domain: str, payload: str, file_path: str) -> None:
    target = url.strip() or domain.strip() or payload.strip()
    input_type = "URL" if url.strip() else "Domain" if domain.strip() else "Payload" if payload.strip() else "File"
    if not target and file_path:
        target = Path(file_path).name
    if not target:
        return

    entry = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "input_type": input_type,
        "target": target,
        "host": analysis.get("host", ""),
        "risk_score": analysis.get("risk_score", ""),
        "threat_level": analysis.get("threat_level", ""),
        "classification": analysis.get("classification") or analysis.get("legitimacy_status", ""),
        "threat_score": analysis.get("threat_score", 0),
        "details": (analysis.get("analysis_summary") or {}).get("website_analysis", ""),
    }

    try:
        rows = json.loads(SEARCH_HISTORY_FILE.read_text(encoding="utf-8")) if SEARCH_HISTORY_FILE.exists() else []
        if not isinstance(rows, list):
            rows = []
    except (OSError, json.DecodeError):
        rows = []
    rows.insert(0, entry)
    SEARCH_HISTORY_FILE.write_text(json.dumps(rows[:100], indent=2), encoding="utf-8")


def virustotal_url_id(url: str) -> str:
    raw = (url or "").strip().encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def virustotal_portal_url(url: str) -> str:
    url_id = virustotal_url_id(url)
    return f"https://www.virustotal.com/gui/url/{url_id}"


def virustotal_lookup(url: str, submit: bool = False) -> dict:
    clean = (url or "").strip()
    if not clean:
        return {"configured": False, "error": "URL required", "malicious": 0, "suspicious": 0, "harmless": 0}

    out = {
        "configured": False,
        "portal_url": virustotal_portal_url(clean),
        "status": "not_configured",
        "message": "Set VT_API_KEY to enable live VirusTotal API lookups.",
        "malicious": 0, "suspicious": 0, "harmless": 0
    }
    api_key = os.environ.get("VT_API_KEY", "").strip()
    if not api_key or "YOUR_VIRUSTOTAL_API_KEY_HERE" in api_key:
        return out

    headers = {"x-apikey": api_key, "Accept": "application/json"}
    out.update({"configured": True, "status": "lookup"})
    url_id = virustotal_url_id(clean)

    try:
        req = Request(f"{VT_API}/urls/{url_id}", headers=headers, method="GET")
        with urlopen(req, timeout=12) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        attrs = data.get("data", {}).get("attributes", {})
        stats = attrs.get("last_analysis_stats", {})
        out.update(
            {
                "status": "complete",
                "stats": stats,
                "malicious": stats.get("malicious", 0),
                "suspicious": stats.get("suspicious", 0),
                "harmless": stats.get("harmless", 0),
                "reputation": attrs.get("reputation", 0),
                "last_analysis_date": attrs.get("last_analysis_date"),
                "message": "VirusTotal report loaded.",
            }
        )
        return out
    except Exception as e:  # noqa: BLE001
        out["error"] = str(e)

    if not submit:
        out["status"] = "unavailable"
        out["message"] = "VirusTotal report unavailable. Open the portal link to inspect manually."
        return out

    try:
        payload = urlencode({"url": clean}).encode("utf-8")
        req = Request(
            f"{VT_API}/urls",
            data=payload,
            headers={**headers, "Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with urlopen(req, timeout=12) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        
        analysis_id = data.get("data", {}).get("id", "")
        if analysis_id:
            import time
            for _ in range(10): # Poll up to 10 times (20 seconds)
                time.sleep(2)
                try:
                    poll_req = Request(f"{VT_API}/analyses/{analysis_id}", headers=headers, method="GET")
                    with urlopen(poll_req, timeout=12) as poll_resp:
                        poll_data = json.loads(poll_resp.read().decode("utf-8", errors="replace"))
                    poll_status = poll_data.get("data", {}).get("attributes", {}).get("status", "")
                    if poll_status == "completed":
                        stats = poll_data.get("data", {}).get("attributes", {}).get("stats", {})
                        out.update({
                            "status": "complete",
                            "stats": stats,
                            "malicious": stats.get("malicious", 0),
                            "suspicious": stats.get("suspicious", 0),
                            "harmless": stats.get("harmless", 0),
                            "reputation": 0,
                            "message": "VirusTotal analysis completed."
                        })
                        return out
                except Exception:
                    pass

        out.update(
            {
                "status": "submitted",
                "analysis_id": analysis_id,
                "message": "URL submitted to VirusTotal. Still analyzing...",
            }
        )
    except Exception as e:  # noqa: BLE001
        out["status"] = "error"
        out["message"] = "VirusTotal API request failed."
        out["error"] = str(e)
    return out


def safe_fetch_url(url: str) -> tuple[str, str]:
    if not url.strip():
        return "", ""
    full = normalize_url(url)
    try:
        req = Request(
            full,
            headers={
                "User-Agent": "ThreatScanner-Edu/1.0 (passive analysis)",
                "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
            },
            method="GET",
        )
        import ssl
        ctx = ssl._create_unverified_context()
        with urlopen(req, timeout=FETCH_TIMEOUT, context=ctx) as resp:
            raw = resp.read(FETCH_MAX_BYTES)
            header_lines = "\n".join(f"{k}: {v}" for k, v in resp.headers.items())
        body = raw.decode("utf-8", errors="replace")
        text = f"###HTTP_HEADERS###\n{header_lines}\n###BODY###\n{body}"
        DATA.mkdir(parents=True, exist_ok=True)
        FETCHED_HTML.write_text(text, encoding="utf-8", errors="replace")
        return str(FETCHED_HTML.resolve()), ""
    except (URLError, OSError, ValueError, Exception) as e:
        return "", str(e)


def run_engine(
    url: str = "",
    domain: str = "",
    payload: str = "",
    file_path: str = "",
    web_content_path: str = "",
    fetch_url: bool = False,
) -> dict:
    DATA.mkdir(parents=True, exist_ok=True)
    wc = web_content_path
    fetch_note = ""
    fetched_html = ""
    if fetch_url and url.strip() and not wc:
        wc, fetch_note = safe_fetch_url(url)
        if wc and not Path(wc).is_file():
            wc = ""
    if wc:
        try:
            fetched_html = Path(wc).read_text(encoding="utf-8", errors="replace")
        except OSError:
            fetched_html = ""

    file_abs = ""
    if file_path.strip():
        fp = Path(file_path)
        if fp.is_file():
            file_abs = str(fp.resolve())

    realtime = realtime_site_analysis(url, fetched_html) if url.strip() else None

    # Default values for realtime attributes
    rt_score = realtime.get("risk_score", 0) if realtime else 0
    rt_ssl = 1 if (realtime and realtime.get("ssl", {}).get("valid")) else 0
    rt_age = realtime.get("domain_age", {}).get("age_days", -1) if (realtime and realtime.get("domain_age", {}).get("age_days") is not None) else -1
    rt_blacklist = 1 if (realtime and realtime.get("blacklist", {}).get("listed")) else 0
    rt_redirect = 1 if (realtime and realtime.get("redirects", {}).get("cross_domain")) else 0
    rt_typo = 1 if (realtime and realtime.get("typosquatting", {}).get("suspicious")) else 0
    rt_insecure_forms = realtime.get("html_signals", {}).get("insecure_form_actions", 0) if realtime else 0
    rt_scripts = realtime.get("html_signals", {}).get("scripts", 0) if realtime else 0
    rt_forms = realtime.get("html_signals", {}).get("forms", 0) if realtime else 0
    rt_passwords = realtime.get("html_signals", {}).get("password_inputs", 0) if realtime else 0
    rt_inline_handlers = realtime.get("html_signals", {}).get("inline_event_handlers", 0) if realtime else 0

    INPUT_FILE.write_text(
        f"url={url.strip()}\n"
        f"domain={domain.strip()}\n"
        f"payload={payload.strip()}\n"
        f"file={file_abs}\n"
        f"web_content={wc.strip()}\n"
        f"realtime_risk_score={rt_score}\n"
        f"ssl_valid={rt_ssl}\n"
        f"domain_age_days={rt_age}\n"
        f"blacklist_listed={rt_blacklist}\n"
        f"redirects_cross={rt_redirect}\n"
        f"typosquatting_susp={rt_typo}\n"
        f"insecure_form_actions={rt_insecure_forms}\n"
        f"scripts_count={rt_scripts}\n"
        f"forms_count={rt_forms}\n"
        f"password_inputs={rt_passwords}\n"
        f"inline_event_handlers={rt_inline_handlers}\n",
        encoding="utf-8",
    )

    if not ENGINE.exists():
        raise FileNotFoundError(f"C engine not found at {ENGINE}. Run build.bat first.")

    proc = subprocess.run(
        [
            str(ENGINE),
            "--analyze",
            str(INPUT_FILE),
            "--out",
            str(ANALYSIS_FILE),
            "--perf",
            str(PERF_FILE),
            "--log",
            str(LOGS_FILE),
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=120,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr or proc.stdout or "Engine failed")

    with ANALYSIS_FILE.open(encoding="utf-8") as f:
        analysis = json.load(f)

    vt_data = None
    if url.strip():
        vt_data = virustotal_lookup(url, submit=True)
        # Re-run realtime analysis with VT data to get the precise weighted scoring
        realtime = realtime_site_analysis(url, fetched_html, vt_data)

        # Override C engine with realistic VirusTotal + Realtime data
        score = realtime.get("risk_score", 0)
        label = realtime.get("risk_label", "SAFE") # SAFE, SUSPICIOUS, DANGEROUS

        # Scale score of 0-100 to a 0-10 index for threat_score
        if label == "SAFE":
            mapped_score = max(0, min(2, round((score / 25) * 2))) if score > 0 else 0
            risk = "LOW RISK"
        elif label == "SUSPICIOUS":
            mapped_score = max(3, min(5, 3 + round(((score - 26) / 29) * 2)))
            risk = "MEDIUM RISK"
        else: # DANGEROUS
            mapped_score = max(6, min(10, 6 + round(((score - 56) / 44) * 4)))
            risk = "HIGH RISK"

        analysis["threat_score"] = mapped_score
        analysis["risk_score"] = risk
        analysis["classification"] = label
        analysis["threat_level"] = label
        analysis["legitimacy_status"] = label
        analysis["confidence_score"] = realtime.get("confidence_percent", 75)

        summary = analysis.setdefault("analysis_summary", {})
        summary["website_analysis"] = label
        summary["final_classification"] = label
        summary["threat_score"] = f"{mapped_score}/10"
        summary["domain_reputation"] = f"Weighted Score: {score}"


    if fetch_note and not analysis.get("url_fetched"):
        analysis["fetch_warning"] = fetch_note

    apply_http_unsafe_policy(analysis, url, realtime)
    append_search_history(analysis, url, domain, payload, file_abs)

    perf = {"algorithms": []}
    if PERF_FILE.exists():
        with PERF_FILE.open(encoding="utf-8") as f:
            perf = json.load(f)

    return {
        "analysis": analysis,
        "performance": perf,
        "engine_output": (proc.stdout or "")[-2500:],
        "realtime_intel": realtime,
        "virustotal": vt_data if url.strip() else None,
    }


def run_folder_scan(paths: list[str]) -> dict:
    DATA.mkdir(parents=True, exist_ok=True)
    PROGRESS_FILE.write_text(
        '{"current":0,"total":0,"percent":0,"status":"starting"}\n',
        encoding="utf-8",
    )
    MANIFEST_FILE.write_text("\n".join(p for p in paths if p) + "\n", encoding="utf-8")

    if not ENGINE.exists():
        raise FileNotFoundError(f"C engine not found at {ENGINE}")

    proc = subprocess.run(
        [
            str(ENGINE),
            "--folder",
            str(MANIFEST_FILE),
            "--folder-out",
            str(FOLDER_RESULT),
            "--progress",
            str(PROGRESS_FILE),
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=300,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr or proc.stdout or "Folder scan failed")

    folder = {}
    if FOLDER_RESULT.exists():
        with FOLDER_RESULT.open(encoding="utf-8") as f:
            folder = json.load(f)
    return {"folder": folder, "engine_output": (proc.stdout or "")[-1500:]}


def save_upload_file(file_storage, session_id: str) -> Path:
    UPLOADS.mkdir(parents=True, exist_ok=True)
    raw_name = file_storage.filename or "upload.bin"
    name = secure_filename(Path(raw_name).name) or "upload.bin"
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED:
        raise ValueError(f"Unsupported file type '{ext}'. Allowed: {sorted(ALLOWED)}")
    dest = UPLOADS / session_id / f"{uuid.uuid4().hex[:8]}_{name}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    file_storage.save(dest)
    return dest


def save_folder_files(files, session_id: str) -> list[str]:
    saved: list[str] = []
    for f in files:
        if not f or not f.filename:
            continue
        rel = f.filename.replace("\\", "/").lstrip("/")
        parts = Path(rel).parts
        base_name = secure_filename(parts[-1]) if parts else secure_filename(f.filename)
        if not base_name:
            continue
        ext = Path(base_name).suffix.lower()
        if ext not in ALLOWED:
            continue
        sub = Path(session_id)
        if len(parts) > 1:
            for part in parts[:-1]:
                safe_part = secure_filename(part) or "dir"
                sub = sub / safe_part
        dest = UPLOADS / sub / f"{uuid.uuid4().hex[:6]}_{base_name}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        f.save(dest)
        saved.append(str(dest.resolve()))
    return saved


@app.route("/")
def index():
    return send_from_directory(WEBSITE, "index.html")


@app.route("/index.html")
def index_html():
    return send_from_directory(WEBSITE, "index.html")


@app.route("/style.css")
def style_css():
    return send_from_directory(WEBSITE, "style.css")


@app.route("/script.js")
def script_js():
    return send_from_directory(WEBSITE, "script.js")


@app.route("/favicon.ico")
def favicon():
    return "", 204


@app.route("/api/website-preview", methods=["POST"])
def website_preview():
    try:
        if request.is_json:
            body = request.get_json(force=True) or {}
            url = body.get("url", "")
        else:
            url = request.form.get("url", "")
        if not url.strip():
            return jsonify({"error": "URL required"}), 400
        preview = fetch_website_preview(url, PREVIEWS)
        if preview.get("reachable"):
            wc, _ = safe_fetch_url(url)
            preview["content_fetched"] = bool(wc)
        return jsonify({"preview": preview})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/virustotal", methods=["POST"])
def virustotal():
    try:
        body = request.get_json(force=True) if request.is_json else request.form
        url = body.get("url", "") if body else ""
        submit = str(body.get("submit", "1")).lower() not in {"0", "false", "no"} if body else True
        if not url.strip():
            return jsonify({"error": "URL required"}), 400
        return jsonify({"virustotal": virustotal_lookup(url, submit=submit)})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/previews/<filename>")
def serve_preview(filename):
    safe = Path(filename).name
    if not re.match(r"^[a-f0-9]+\.png$", safe):
        abort(404)
    path = PREVIEWS / safe
    if not path.is_file():
        abort(404)
    return send_from_directory(PREVIEWS, safe, mimetype="image/png")


@app.route("/api/uploads", methods=["GET"])
def list_uploads():
    items = load_registry(UPLOADS)
    public = [
        {
            "id": it["id"],
            "name": it["name"],
            "size": it["size"],
            "uploaded_at": it["uploaded_at"],
        }
        for it in items
        if Path(it.get("path", "")).is_file()
    ]
    return jsonify({"files": public})


@app.route("/api/uploads", methods=["POST"])
def upload_files():
    try:
        session = uuid.uuid4().hex[:10]
        added = []
        for f in request.files.getlist("files"):
            if f and f.filename:
                dest = save_upload_file(f, session)
                entry = add_upload(UPLOADS, dest, f.filename)
                added.append(
                    {
                        "id": entry["id"],
                        "name": entry["name"],
                        "size": entry["size"],
                        "uploaded_at": entry["uploaded_at"],
                    }
                )
        if not added and request.files.get("file"):
            f = request.files["file"]
            dest = save_upload_file(f, session)
            entry = add_upload(UPLOADS, dest, f.filename)
            added.append(
                {
                    "id": entry["id"],
                    "name": entry["name"],
                    "size": entry["size"],
                    "uploaded_at": entry["uploaded_at"],
                }
            )
        if not added:
            return jsonify({"error": "No files uploaded"}), 400
        return jsonify({"files": added})
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/uploads/<file_id>", methods=["DELETE"])
def remove_upload(file_id):
    if delete_upload(UPLOADS, file_id):
        return jsonify({"ok": True, "id": file_id})
    return jsonify({"error": "File not found"}), 404


@app.route("/api/uploads/clear", methods=["POST"])
def clear_uploads():
    n = clear_all(UPLOADS)
    return jsonify({"ok": True, "removed": n})


@app.route("/api/analyze", methods=["POST"])
def analyze():
    try:
        session = uuid.uuid4().hex[:10]
        file_path = ""
        fetch_url = True
        preview_data = None

        if request.content_type and "multipart/form-data" in request.content_type:
            url = request.form.get("url", "") or ""
            domain = request.form.get("domain", "") or ""
            payload = request.form.get("payload", "") or ""
            fetch_url = request.form.get("fetch_url", "1") != "0"
            file_id = request.form.get("file_id", "") or ""

            if file_id:
                entry = get_upload(UPLOADS, file_id)
                if entry:
                    file_path = entry["path"]

            upload = request.files.get("file")
            if upload and upload.filename and not file_path:
                dest = save_upload_file(upload, session)
                add_upload(UPLOADS, dest, upload.filename)
                file_path = str(dest.resolve())

            uploads = request.files.getlist("files")
            if not file_path and uploads:
                for u in uploads:
                    if u and u.filename:
                        dest = save_upload_file(u, session)
                        add_upload(UPLOADS, dest, u.filename)
                        file_path = str(dest.resolve())
                        break
        else:
            body = request.get_json(force=True) or {}
            url = body.get("url", "") or ""
            domain = body.get("domain", "") or ""
            payload = body.get("payload", "") or ""
            fetch_url = body.get("fetch_url", True)
            file_id = body.get("file_id", "")
            preview_data = body.get("preview")
            if file_id:
                entry = get_upload(UPLOADS, file_id)
                if entry:
                    file_path = entry["path"]

        if not (url.strip() or domain.strip() or payload.strip() or file_path):
            return jsonify({"error": "Provide URL, domain, payload, or upload a file"}), 400

        result = run_engine(url, domain, payload, file_path, fetch_url=fetch_url)
        if preview_data:
            result["preview"] = preview_data
        elif url.strip():
            result["preview"] = fetch_website_preview(url, PREVIEWS)
        return jsonify(result)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except FileNotFoundError as e:
        return jsonify({"error": str(e)}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/folder-scan", methods=["POST"])
def folder_scan():
    try:
        session = uuid.uuid4().hex[:12]
        saved: list[str] = []

        if request.content_type and "multipart/form-data" in request.content_type:
            files = request.files.getlist("files")
            saved = save_folder_files(files, session)
        else:
            body = request.get_json(force=True) or {}
            for p in body.get("paths", []):
                fp = Path(p)
                if fp.is_file() and fp.suffix.lower() in ALLOWED:
                    saved.append(str(fp.resolve()))

        if not saved:
            return jsonify({"error": "No supported files in folder upload"}), 400

        return jsonify(run_folder_scan(saved))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/scan-progress")
def scan_progress():
    if PROGRESS_FILE.exists():
        try:
            return jsonify(json.loads(PROGRESS_FILE.read_text(encoding="utf-8")))
        except json.JSONDecodeError:
            pass
    return jsonify({"current": 0, "total": 0, "percent": 0, "status": "idle"})


@app.route("/api/history", methods=["GET"])
def history():
    csv = LOGS_FILE.read_text(encoding="utf-8", errors="replace") if LOGS_FILE.exists() else ""
    searches = []
    if SEARCH_HISTORY_FILE.exists():
        try:
            loaded = json.loads(SEARCH_HISTORY_FILE.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                searches = loaded
        except (OSError, json.JSONDecodeError):
            searches = []
    return jsonify({"csv": csv, "searches": searches})


@app.route("/<path:filename>")
def website_static(filename):
    if filename.startswith("api/"):
        abort(404)
    safe = Path(filename).name
    target = WEBSITE / safe
    if not target.is_file():
        abort(404)
    return send_from_directory(WEBSITE, safe)


if __name__ == "__main__":
    if not WEBSITE.joinpath("index.html").is_file():
        print(f"[ERROR] Missing {WEBSITE / 'index.html'}")
        sys.exit(1)
    DATA.mkdir(parents=True, exist_ok=True)
    UPLOADS.mkdir(parents=True, exist_ok=True)
    PREVIEWS.mkdir(parents=True, exist_ok=True)
    print("=" * 60)
    print(" Real-Time Threat Detection System")
    print(" Dashboard: http://127.0.0.1:5000/")
    print("=" * 60)
    app.run(host="127.0.0.1", port=5000, debug=False, threaded=True)
