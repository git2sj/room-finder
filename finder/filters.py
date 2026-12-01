"""Decide which listings match your settings."""
from .common import age_in_days, contains_any

def _text(item, *fields):
    return " ".join(str(item.get(f) or "") for f in fields)


def job_ok(item, cfg, final=True):
    """final=False is a quick pre-check before we've opened the ad page."""
    title = item.get("title", "")
    if contains_any(title, cfg.get("exclude_words") or []):
        return False
    if contains_any(item.get("company", ""), cfg.get("exclude_companies") or []):
        return False
    desc_ex = cfg.get("exclude_description_words") or []
    if desc_ex and item.get("description") and contains_any(item["description"], desc_ex):
        return False
    locs = cfg.get("locations") or []
    if locs and not contains_any(_text(item, "location", "title", "description"), locs):
        if final or item.get("location"):
            return False
    lo, hi = item.get("price_min"), item.get("price_max")
    min_sal = cfg.get("min_salary") or 0
    if hi is not None and min_sal and hi < min_sal:
        return False
    if final and hi is None and cfg.get("hide_jobs_without_salary"):
        return False
    types = cfg.get("job_types") or []
    jt = (item.get("props") or {}).get("Job type")
    if final and types and jt and not contains_any(jt, types):
        return False
    kws = cfg.get("keywords") or []
    if final and kws and not item.get("trust_search") and not contains_any(_text(item, "title", "description", "category"), kws):
        return False
    return True


def housing_ok(item, cfg, final=True):
    text = _text(item, "title", "description")
    max_age = cfg.get("max_age_days") or 0
    if max_age:
        age = age_in_days(item.get("posted"))
        if age is not None and age > max_age:
            return False
    if contains_any(text, cfg.get("exclude_words") or []):
        return False
    lo, hi = item.get("price_min"), item.get("price_max")
    mn, mx = cfg.get("min_price") or 0, cfg.get("max_price") or 0
    if lo is not None:
        if mx and lo > mx:
            return False
        if mn and hi < mn:
            return False
    beds = item.get("beds")
    if beds is not None and (cfg.get("min_bedrooms") or 0) > beds:
        return False
    types = [t.lower().strip() for t in cfg.get("types") or []]
    if item.get("category") == "Room / Annex" and ("annex" in types) != ("room" in types):
        only = "annex" if "annex" in types else "room"
        if final and not contains_any(text, [only, "boarding", "bodim"] if only == "room" else [only]):
            return False
    must = cfg.get("must_mention_any") or []
    if final and must and not contains_any(text, must):
        return False
    return True
