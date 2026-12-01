"""Room Finder - daily house + room/annex/bodim search (ikman.lk, bodim.lk).

Run:  python run.py
Reads settings.yaml, searches the sites, updates data/listings.json and
writes output/rooms.xlsx with two sheets: Houses, Rooms & Annexes.
Optional email if EMAIL_* secrets are set.
"""
import json
import os
import smtplib
import sys
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path

import yaml

from finder import bodim, ikman
from finder.common import FetchError, parse_money
from finder.excel import write_workbook
from finder.filters import housing_ok

ROOT = Path(__file__).parent
STATE = ROOT / "data" / "listings.json"
OUTPUT = ROOT / "output" / "rooms.xlsx"
SL_TZ = timezone(timedelta(hours=5, minutes=30))
GROUPS = ("houses", "rooms")

run_log = []


def log(msg):
    print(msg, flush=True)
    run_log.append(msg)


def load_state():
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return {}


def save_state(state):
    STATE.parent.mkdir(exist_ok=True)
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")


def collect(settings, known_keys):
    out_cfg = settings.get("output", {})
    pages = int(out_cfg.get("pages_per_search", 2))
    found = []
    for group in GROUPS:
        cfg = settings.get(group) or {}
        if not cfg.get("enabled", True):
            continue
        sources = cfg.get("sources") or {}
        if sources.get("ikman", True):
            for i in ikman.search_housing(cfg, pages, log):
                i["group"] = group
                if housing_ok(i, cfg, final=False):
                    found.append(i)
        if sources.get("bodim", True):
            for i in bodim.search(cfg, group, log, fetch_details=out_cfg.get("fetch_details", True)):
                if housing_ok(i, cfg, final=False):
                    found.append(i)
    unique = {}
    for i in found:
        unique.setdefault(i["key"], i)
    return list(unique.values())


def main():
    settings = yaml.safe_load((ROOT / "settings.yaml").read_text(encoding="utf-8")) or {}
    out_cfg = settings.get("output", {})
    today = datetime.now(SL_TZ).strftime("%Y-%m-%d")
    state = load_state()

    candidates = collect(settings, set(state))
    log(f"{len(candidates)} listings passed the quick check")

    budget = int(out_cfg.get("max_details_per_run", 120)) if out_cfg.get("fetch_details", True) else 0
    for item in candidates:
        old = state.get(item["key"])
        if old:
            old["last_seen"] = today
            old["group"] = item["group"]
            continue
        if not item.get("details_fetched") and budget > 0 and item["source"] == "ikman.lk":
            budget -= 1
            try:
                ikman.fetch_details(item)
                item["price_min"], item["price_max"] = parse_money(item.get("price_text"))
            except (FetchError, KeyError, ValueError) as e:
                log(f"could not open {item['url']}: {e}")
        item["first_seen"] = item["last_seen"] = today
        state[item["key"]] = item

    cutoff = (datetime.now(SL_TZ) - timedelta(days=int(out_cfg.get("keep_days", 21)))).strftime("%Y-%m-%d")
    state = {k: v for k, v in state.items() if v.get("last_seen", v["first_seen"]) >= cutoff}
    save_state(state)

    # Re-apply current settings, so editing settings.yaml cleans the sheets too
    results = {}
    for group in GROUPS:
        cfg = settings.get(group) or {}
        results[group] = [i for i in state.values()
                          if i.get("group") == group and housing_ok(i, cfg)] if cfg.get("enabled", True) else []
    new = {g: sum(1 for i in results[g] if i["first_seen"] == today) for g in GROUPS}
    log(f"Done: {new['houses']} new houses, {new['rooms']} new rooms/annexes today")

    OUTPUT.parent.mkdir(exist_ok=True)
    write_workbook(OUTPUT, results, today, run_log, settings)
    print(f"Saved {OUTPUT}")
    send_email(today, new)


def send_email(today, new):
    user, pw, to = (os.environ.get(k, "").strip() for k in ("EMAIL_USER", "EMAIL_APP_PASSWORD", "EMAIL_TO"))
    if not (user and pw):
        return
    msg = EmailMessage()
    msg["Subject"] = f"Room Finder {today}: {new['houses']} new houses, {new['rooms']} new rooms/annexes"
    msg["From"], msg["To"] = user, to or user
    msg.set_content(f"Good morning!\n\nNew today: {new['houses']} houses and {new['rooms']} rooms/annexes.\n"
                    "The full sheet is attached (green rows are new).\n")
    msg.add_attachment(OUTPUT.read_bytes(), maintype="application",
                       subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       filename=f"rooms-{today}.xlsx")
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as s:
            s.login(user, pw)
            s.send_message(msg)
        print("Email sent")
    except Exception as e:
        print(f"Email failed: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
