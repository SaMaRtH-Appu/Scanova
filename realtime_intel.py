"""Real-time website intelligence helpers (best-effort, read-only)."""

from __future__ import annotations

import json
import re
import socket
import ssl
import ipaddress
import math
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.error import URLError
from urllib.parse import urlparse, urlencode
from urllib.request import Request, urlopen


TRUSTED_BRANDS = [
    "google",
    "github",
    "microsoft",
    "openai",
    "paypal",
    "amazon",
    "apple",
    "facebook",
    "instagram",
    "linkedin",
    "netflix",
    "zoom",
    "chase",
    "wellsfargo",
    "binance",
    "coinbase",
    "walmart",
    "steam",
    "twitter",
    "microsoftonline",
    "adobe",
    "dropbox",
]

SUSPICIOUS_TLDS = {".xyz", ".tk", ".top", ".click", ".loan", ".work", ".gq", ".ml", ".cf"}
PHISHING_TOKENS = {"login", "signin", "verify", "secure", "bank", "account", "update", "wallet", "free", "gift"}


class _HtmlSignalsParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.script_count = 0
        self.form_count = 0
        self.password_forms = 0
        self.insecure_form_actions = 0
        self.inline_event_handlers = 0

    def handle_starttag(self, tag, attrs):
        ad = dict(attrs)
        if tag.lower() == "script":
            self.script_count += 1
            if "src" not in ad:
                self.inline_event_handlers += 1
        if tag.lower() == "form":
            self.form_count += 1
            action = str(ad.get("action", "")).strip().lower()
            if action.startswith("http://"):
                self.insecure_form_actions += 1
        if tag.lower() == "input" and str(ad.get("type", "")).lower() == "password":
            self.password_forms += 1
        for k in ad.keys():
            if str(k).lower().startswith("on"):
                self.inline_event_handlers += 1


def _normalize_url(url: str) -> str:
    u = (url or "").strip()
    if not u:
        return ""
    if not re.match(r"^https?://", u, re.I):
        u = "https://" + u
    return u


def _host_from_url(url: str) -> str:
    parsed = urlparse(url)
    return (parsed.netloc or "").split("@")[-1].split(":")[0].lower()


def _base_domain(host: str) -> str:
    parts = [p for p in (host or "").split(".") if p]
    if len(parts) >= 2:
        return ".".join(parts[-2:])
    return host or ""


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(
                min(
                    prev[j] + 1,
                    cur[j - 1] + 1,
                    prev[j - 1] + (0 if ca == cb else 1),
                )
            )
        prev = cur
    return prev[-1]


def typo_squatting_indicator(host: str) -> dict:
    if not host:
        return {"suspicious": False, "match": "", "distance": 0}
    label = host.split(".")[0]
    best = ("", 99)
    for brand in TRUSTED_BRANDS:
        d = _levenshtein(label, brand)
        if d < best[1]:
            best = (brand, d)
    suspicious = best[1] == 1 or (best[1] == 2 and len(label) > 6)
    return {"suspicious": suspicious, "match": best[0], "distance": best[1]}


def lexical_host_risk(host: str) -> dict:
    if not host:
        return {"score": 0, "reasons": []}
    h = host.lower()
    score = 0
    reasons = []
    if any(h.endswith(t) for t in SUSPICIOUS_TLDS):
        score += 2
        reasons.append("Suspicious TLD")
    hyphens = h.count("-")
    if hyphens >= 2:
        score += 1
        reasons.append("Hyphen-heavy hostname")
    labels = re.split(r"[.-]", h)
    bait = sum(1 for x in labels if x in PHISHING_TOKENS)
    if bait >= 2:
        score += 2
        reasons.append("Multiple phishing keywords in hostname")
    elif bait == 1:
        score += 1
        reasons.append("Phishing-like keyword in hostname")
    return {"score": score, "reasons": reasons}


def ssl_info(host: str) -> dict:
    out = {"valid": False, "issuer": "", "not_after": "", "days_left": None, "error": ""}
    if not host:
        out["error"] = "No host"
        return out
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((host, 443), timeout=6) as sock:
            with ctx.wrap_socket(sock, server_hostname=host) as tls:
                cert = tls.getpeercert()
        na = cert.get("notAfter")
        issuer = cert.get("issuer", [])
        issuer_name = ""
        if issuer:
            flat = []
            for part in issuer:
                for k, v in part:
                    flat.append(f"{k}={v}")
            issuer_name = ", ".join(flat)
        if na:
            exp = datetime.strptime(na, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
            now = datetime.now(timezone.utc)
            days_left = int((exp - now).total_seconds() // 86400)
            out["days_left"] = days_left
            out["not_after"] = exp.isoformat()
            out["valid"] = days_left >= 0
        out["issuer"] = issuer_name
        return out
    except Exception as e:  # noqa: BLE001
        out["error"] = str(e)
        return out


def domain_age_info(host: str) -> dict:
    out = {"age_days": None, "registered_at": "", "source": "rdap", "error": ""}
    if not host:
        out["error"] = "No host"
        return out
    try:
        req = Request(f"https://rdap.org/domain/{host}", headers={"Accept": "application/json"})
        with urlopen(req, timeout=8) as r:
            data = json.loads(r.read().decode("utf-8", errors="replace"))
        events = data.get("events", [])
        reg = None
        for ev in events:
            action = str(ev.get("eventAction", "")).lower()
            if action in {"registration", "registered"}:
                reg = ev.get("eventDate")
                break
        if reg:
            dt = datetime.fromisoformat(reg.replace("Z", "+00:00"))
            age_days = int((datetime.now(timezone.utc) - dt).total_seconds() // 86400)
            out["registered_at"] = dt.isoformat()
            out["age_days"] = max(age_days, 0)
        return out
    except Exception as e:  # noqa: BLE001
        out["error"] = str(e)
        return out


def urlhaus_blacklist_check(url: str) -> dict:
    out = {"listed": False, "threat": "", "error": "", "source": "urlhaus"}
    try:
        payload = urlencode({"url": url}).encode("utf-8")
        req = Request(
            "https://urlhaus-api.abuse.ch/v1/url/",
            data=payload,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with urlopen(req, timeout=8) as r:
            data = json.loads(r.read().decode("utf-8", errors="replace"))
        out["listed"] = data.get("query_status") == "ok"
        if out["listed"]:
            out["threat"] = data.get("threat", "") or data.get("url_status", "")
        return out
    except Exception as e:  # noqa: BLE001
        out["error"] = str(e)
        return out


def redirect_info(url: str) -> dict:
    out = {"redirects": 0, "final_url": url, "cross_domain": False, "error": ""}
    try:
        req = Request(url, headers={"User-Agent": "ThreatScanner-Realtime/1.0"}, method="GET")
        import ssl
        ctx = ssl._create_unverified_context()
        with urlopen(req, timeout=10, context=ctx) as r:
            final = r.geturl() or url
        out["final_url"] = final
        src_h = _host_from_url(url)
        dst_h = _host_from_url(final)
        out["cross_domain"] = bool(
            src_h and dst_h and _base_domain(src_h) != _base_domain(dst_h)
        )
        out["redirects"] = 1 if final != url else 0
        return out
    except URLError as e:
        out["error"] = str(e)
        return out
    except Exception as e:  # noqa: BLE001
        out["error"] = str(e)
        return out


def html_signals(html: str) -> dict:
    parser = _HtmlSignalsParser()
    try:
        parser.feed(html or "")
    except Exception:  # noqa: BLE001
        pass
    return {
        "scripts": parser.script_count,
        "forms": parser.form_count,
        "password_inputs": parser.password_forms,
        "insecure_form_actions": parser.insecure_form_actions,
        "inline_event_handlers": parser.inline_event_handlers,
    }

def ip_based_indicator(host: str) -> dict:
    if not host:
        return {"is_ip": False}
    try:
        ipaddress.ip_address(host)
        return {"is_ip": True}
    except ValueError:
        return {"is_ip": False}

def url_entropy_indicator(url: str) -> dict:
    if not url:
        return {"entropy": 0.0, "high_entropy": False}
    
    parsed = urlparse(url)
    path_query = parsed.path + parsed.query
    if not path_query:
        return {"entropy": 0.0, "high_entropy": False}
        
    counts = {}
    for c in path_query:
        counts[c] = counts.get(c, 0) + 1
        
    entropy = 0.0
    length = len(path_query)
    for count in counts.values():
        p = count / length
        entropy -= p * math.log2(p)
        
    # Standard threshold for English text vs random strings is often around 4.5 - 5.0
    return {"entropy": round(entropy, 2), "high_entropy": entropy > 4.8}


TRUSTED_DOMAINS = [
    "google.com", "github.com", "microsoft.com", "openai.com", "amazon.com",
    "paypal.com", "linkedin.com", "cloudflare.com", "microsoftonline.com",
    "apple.com", "facebook.com", "instagram.com", "netflix.com", "zoom.us",
    "zoom.com", "chase.com", "wellsfargo.com", "binance.com", "coinbase.com",
    "walmart.com", "twitter.com", "adobe.com", "dropbox.com", "salesforce.com",
    "wikipedia.org", "yahoo.com", "live.com", "outlook.com"
]


def is_trusted_brand(host: str) -> bool:
    if not host:
        return False
    h = host.lower()
    if h == "localhost" or h == "127.0.0.1" or h == "::1":
        return True
    for domain in TRUSTED_DOMAINS:
        if h == domain or h.endswith("." + domain):
            return True
    return False


def is_random_domain_pattern(host: str) -> bool:
    if not host:
        return False
    parts = [p for p in host.split(".") if p]
    if len(parts) < 2:
        return False
    # Use the primary domain label (e.g., "google" from "google.com")
    label = parts[-2]
    if len(label) < 8:
        return False
    
    # Calculate Shannon entropy
    counts = {}
    for c in label:
        counts[c] = counts.get(c, 0) + 1
    entropy = 0.0
    for count in counts.values():
        p = count / len(label)
        entropy -= p * math.log2(p)
        
    unique_ratio = len(counts) / len(label)
    
    vowels = set("aeiouy")
    has_vowels = any(c in vowels for c in label)
    
    consonant_run = 0
    max_consonant_run = 0
    for c in label:
        if c.isalpha() and c not in vowels:
            consonant_run += 1
            max_consonant_run = max(max_consonant_run, consonant_run)
        else:
            consonant_run = 0
            
    # Exclude matches containing known trusted brand keywords or trusted domains
    if is_trusted_brand(host) or any(brand in label for brand in TRUSTED_BRANDS):
        return False
        
    if (entropy > 3.6 and unique_ratio > 0.7) or (not has_vowels and len(label) >= 6) or max_consonant_run >= 5:
        return True
    return False


def realtime_site_analysis(url: str, fetched_html: str = "", vt_data: dict | None = None) -> dict:
    normalized = _normalize_url(url)
    host = _host_from_url(normalized)
    
    # Run active checks
    ssli = ssl_info(host)
    age = domain_age_info(host)
    bl = urlhaus_blacklist_check(normalized) if normalized else {"listed": False, "error": "No URL"}
    redir = redirect_info(normalized) if normalized else {"redirects": 0, "error": "No URL"}
    htmls = html_signals(fetched_html)
    ip_check = ip_based_indicator(host)
    entropy_check = url_entropy_indicator(normalized)
    
    score = 0
    reasons = []
    
    # 1. HTTP Only (+15)
    parsed = urlparse(normalized)
    scheme = parsed.scheme.lower()
    is_http = (scheme == "http")
    if is_http:
        score += 15
        reasons.append("Plain HTTP connection (insecure)")
        
    # 2. SSL check (Valid SSL: -15, Invalid SSL: +30)
    if not is_http:
        if ssli.get("valid") is True:
            score -= 15
            reasons.append("Valid SSL certificate")
        else:
            score += 30
            reasons.append("Invalid or missing SSL certificate")
            
    # 3. Suspicious TLD (+20)
    matched_tld = None
    for t in SUSPICIOUS_TLDS:
        if host.endswith(t):
            matched_tld = t
            break
    if matched_tld:
        score += 20
        reasons.append(f"Suspicious top-level domain ({matched_tld})")
        
    # 4. IP-address URL (+35)
    if ip_check.get("is_ip"):
        score += 35
        reasons.append("IP-based URL instead of a domain name")
        
    # 5. Phishing keywords (+20)
    has_phish_words = False
    found_words = []
    for word in ["login", "signin", "verify", "secure", "bank", "account", "update", "wallet", "free", "gift", "auth"]:
        if word in host:
            found_words.append(word)
            has_phish_words = True
            
    if has_phish_words:
        if is_trusted_brand(host):
            # Suppress phishing keywords for trusted brand domains (False Positive Reduction)
            pass
        else:
            score += 20
            reasons.append(f"Deceptive phishing keyword(s) in hostname: {', '.join(found_words)}")
            
    # 6. High URL entropy (+25)
    if entropy_check.get("high_entropy") or entropy_check.get("entropy", 0) > 4.8:
        score += 25
        reasons.append(f"High URL entropy ({entropy_check.get('entropy')} score)")
        
    # 7. Random generated domain pattern (+40)
    if is_random_domain_pattern(host):
        score += 40
        reasons.append("Randomly generated domain pattern (possible DGA)")
        
    # 8. Trusted domain age (-20)
    age_days = age.get("age_days")
    if age_days is not None and age_days >= 365:
        score -= 20
        reasons.append(f"Trusted domain age (mature domain: {age_days} days)")
    elif age_days is not None and age_days < 30:
        reasons.append(f"Domain is very new (registered {age_days} days ago)")
        
    # 9. VirusTotal malicious detection (+50)
    if vt_data and vt_data.get("status") == "complete":
        mal = vt_data.get("malicious", 0)
        if mal > 0:
            score += 50
            reasons.append(f"VirusTotal malicious detection ({mal} engines flagged)")
        else:
            # 10. Clean VirusTotal report (-25)
            score -= 25
            reasons.append("Clean VirusTotal report (0 engines flagged)")
            
    # Additional: Blacklist Feed (URLHaus) check
    if bl.get("listed"):
        score += 50
        reasons.append("Listed in active malware/phishing blocklist feed")
        
    # Final classification
    if score <= 25:
        label = "SAFE"
    elif score <= 55:
        label = "SUSPICIOUS"
    else:
        label = "DANGEROUS"
        
    confidence = min(99, max(50, 60 + score // 2))
    
    return {
        "url": normalized,
        "host": host,
        "risk_label": label,
        "risk_score": score,
        "confidence_percent": confidence,
        "reasons": reasons,
        "domain_age": age,
        "ssl": ssli,
        "blacklist": bl,
        "redirects": redir,
        "html_signals": htmls,
        "ip_based": ip_check,
        "entropy": entropy_check,
    }


