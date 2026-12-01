"""Shared helpers: polite HTTP fetching and text utilities."""
import json
import re
import time

import requests

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

DELAY_SECONDS = 1.5  # pause between requests so we don't hammer the sites
_session = requests.Session()
_session.headers.update(HEADERS)
_last_request = 0.0
_blocked_hosts = set()


class FetchError(Exception):
    pass


class BlockedError(FetchError):
    """The site refused us (403/429/999). We respect that and stop for this run."""


def fetch(url, retries=2, headers=None):
    """GET a page politely. Returns (final_url, text). Raises FetchError."""
    global _last_request
    host = url.split("/")[2]
    if host in _blocked_hosts:
        raise BlockedError(f"{host} refused earlier requests in this run - skipped")
    last_err = None
    for attempt in range(retries + 1):
        wait = DELAY_SECONDS - (time.time() - _last_request)
        if wait > 0:
            time.sleep(wait)
        try:
            r = _session.get(url, timeout=30, headers=headers or {})
        except Exception as e:  # network hiccup
            _last_request = time.time()
            last_err = e
            time.sleep(3 * (attempt + 1))
            continue
        _last_request = time.time()
        if r.status_code == 404:
            raise FetchError(f"404 Not Found: {url}")
        if r.status_code in (403, 429, 999):
            _blocked_hosts.add(host)
            raise BlockedError(f"{host} refused automated access (HTTP {r.status_code})")
        if r.status_code >= 500:
            last_err = f"HTTP {r.status_code}"
            time.sleep(3 * (attempt + 1))
            continue
        if r.status_code >= 400:
            raise FetchError(f"HTTP {r.status_code}: {url}")
        return r.url, r.text
    raise FetchError(f"Could not load {url}: {last_err}")


def extract_ikman_data(html):
    """ikman.lk pages carry all their data as JSON in `window.initialData = {...}`."""
    m = re.search(r"window\.initialData\s*=\s*(\{.*?\})\s*</script>", html, re.S)
    if not m:
        raise FetchError("ikman page did not contain listing data (layout may have changed)")
    return json.loads(m.group(1))


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.strip().lower()).strip("-")


def parse_money(text):
    """'Rs 30,000 - 60,000 /month' -> (30000, 60000). Single price -> (x, x)."""
    if not text:
        return None, None
    t = text.lower().replace(",", "")
    nums = []
    for num, unit in re.findall(r"(\d+(?:\.\d+)?)\s*(lakhs|lakh|million|mn|m|k)?\b", t):
        v = float(num)
        if unit in ("lakh", "lakhs"):
            v *= 100_000
        elif unit in ("mn", "million"):
            v *= 1_000_000
        elif unit == "m":
            v *= 1_000_000
        elif unit == "k":
            v *= 1_000
        if v >= 500:  # ignore stray small numbers like "2 BR"
            nums.append(int(v))
    if not nums:
        return None, None
    return min(nums), max(nums)


def contains_any(text, words):
    t = (text or "").lower()
    return any(w.lower().strip() in t for w in words if w and w.strip())
