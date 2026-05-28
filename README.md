# Real-Time Website, URL, File & Folder Threat Detection System

Pattern-matching cybersecurity analyzer for educational use. **All threat detection runs in C** (Aho-Corasick, KMP, Rabin-Karp, Boyer-Moore). Python/Flask only serves the dashboard and passes inputs to the engine.

**This system does NOT exploit websites, attack targets, or perform penetration testing.**

---

## Features

| Capability | Description |
|------------|-------------|
| **URL analysis** | Host heuristics, query/path scanning, phishing TLD & bait-word detection |
| **Live page fetch** | Safe passive HTTP GET; HTML + headers analyzed in C |
| **Payload scan** | SQLi, XSS, command injection, obfuscation patterns |
| **File upload** | `.txt` `.log` `.csv` `.html` `.js` `.php` `.json` `.xml` `.pdf` `.doc` `.docx` |
| **Folder scan** | Recursive multi-file scan with progress JSON |
| **Risk levels** | SAFE · LOW RISK · MEDIUM RISK · HIGH RISK · DANGEROUS |
| **Dashboard** | Dark cyber UI, charts, history, confidence score |

---

## Expected results (examples)

| Input | Typical result |
|-------|----------------|
| `google.com` | **SAFE** |
| `github.com` | **SAFE** |
| `paypal-login-secure-freegift.xyz` | **HIGH RISK** (phishing heuristics) |
| `example.com?id=' OR 1=1 --` | **MEDIUM RISK** + SQL patterns |
| `example.com?q=<script>alert(1)</script>` | **HIGH RISK** + XSS patterns |

---

## Project structure

```
├── core/                 # C detection engine
│   ├── main.c            # CLI + --analyze + --folder
│   ├── analyzer.c        # Orchestration + JSON output
│   ├── risk.c            # Host/content heuristics + risk finalize
│   ├── url_parse.c       # URL → host vs query (no scan on bare host)
│   ├── url_intel.c       # Reputation-style heuristics
│   ├── web_content.c     # Safe HTML/header vulnerability indicators
│   ├── file_scan.c       # Text + PDF/DOC binary string extraction
│   ├── folder_scan.c     # Manifest-based folder reports
│   └── aho_corasick.c, kmp.c, rabin_karp.c, boyer_moore.c
├── data/
│   ├── signatures.txt    # Attack patterns (content-only)
│   └── uploads/          # Uploaded files
├── website/              # Dashboard (display only)
├── server.py             # Flask bridge
├── build.bat             # Windows build
└── start-dashboard.bat   # Build + run server
```

---

## Quick start (Windows)

### 1. Build C engine
```powershell
cd "DAA Mini Project"
.\build.bat
```

### 2. Install Python dependency
```powershell
pip install -r requirements.txt
```

### 3. Start dashboard
```powershell
.\start-dashboard.bat
```
Open **http://127.0.0.1:5000/**

---

## CLI usage

```powershell
# Analyze from input file
.\threat.exe --analyze data\input_request.txt

# Direct arguments
.\threat.exe --url "example.com?id=' OR 1=1 --"

# Folder manifest (one file path per line)
.\threat.exe --folder data\folder_manifest.txt
```

`data/input_request.txt` format:
```
url=https://example.com
domain=
payload=
file=C:\path\to\file.txt
web_content=C:\path\to\fetched_content.txt
```

---

## API endpoints

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/analyze` | URL / domain / payload / file scan |
| POST | `/api/folder-scan` | Multi-file folder upload |
| GET | `/api/scan-progress` | Folder scan progress JSON |
| GET | `/api/history` | CSV detection log |

---

## Algorithms (C only)

1. **Aho-Corasick** — primary multi-pattern matcher (threat recording)
2. **KMP** — confirms patterns, benchmarked
3. **Rabin-Karp** — benchmarked rolling hash
4. **Boyer-Moore** — benchmarked skip search

Performance comparison is written to `data/performance.json` and shown in dashboard charts.

---

## Viva / demo tips

1. Show `google.com` → SAFE (benign host, no query attacks).
2. Show phishing domain → HIGH RISK with heuristic cards.
3. Show SQLi/XSS URLs → pattern matches from `signatures.txt`.
4. Upload `data/samples/malicious_sample.txt` → DANGEROUS.
5. Select a folder → combined folder report + progress bar.
6. Open `core/aho_corasick.c` to explain automaton implementation.

---

## Requirements

- **GCC** (MinGW on Windows)
- **Python 3.8+** with Flask

---

## License / disclaimer

Educational project only. Use only on systems and content you are authorized to analyze.
