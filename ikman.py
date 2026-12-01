"""ikman.lk scraper (jobs + house / annex / room / apartment rentals)."""
import re
from urllib.parse import quote

from .common import FetchError, extract_ikman_data, fetch, parse_money, slugify

BASE = "https://ikman.lk"

HOUSING_CATEGORIES = {
    "house": "house-rentals",
    "annex": "room-annex-rentals",
    "room": "room-annex-rentals",
    "apartment": "apartment-rentals",
}


def _serp_url(location_slug, category_slug, page, query="", min_price=0, max_price=0):
    url = f"{BASE}/en/ads/{location_slug}/{category_slug}?sort=date&order=desc&page={page}"
    if query:
        url += "&query=" + quote(query)
    if min_price:
        url += f"&money.price.minimum={int(min_price)}"
    if max_price:
        url += f"&money.price.maximum={int(max_price)}"
    return url


def _read_serp(url):
    _, html = fetch(url)
    data = extract_ikman_data(html)
    ads_block = data["serp"]["ads"]["data"]
    ads = list(ads_block.get("ads") or []) + list(ads_block.get("topAds") or [])
    total = (ads_block.get("paginationData") or {}).get("total", 0)
    return ads, total


def _search(location_slug, category_slug, pages, log, **kw):
    found = {}
    for page in range(1, pages + 1):
        url = _serp_url(location_slug, category_slug, page, **kw)
        try:
            ads, total = _read_serp(url)
        except FetchError as e:
            log(f"ikman: {e}")
            if page == 1:
                return None
            break
        for ad in ads:
            found[ad["id"]] = ad
        if page * 25 >= total:
            break
    return list(found.values())


def _base_item(ad, kind):
    beds = baths = None
    m = re.search(r"Beds?:\s*(\d+)", ad.get("details") or "")
    if m:
        beds = int(m.group(1))
    m = re.search(r"Baths?:\s*(\d+)", ad.get("details") or "")
    if m:
        baths = int(m.group(1))
    return {
        "key": f"ikman:{ad['id']}",
        "source": "ikman.lk",
        "kind": kind,
        "title": (ad.get("title") or "").strip(),
        "company": (ad.get("subtitle") or ad.get("shopName") or "").strip(),
        "category": (ad.get("category") or {}).get("name", ""),
        "location": ad.get("location") or "",
        "price_text": ad.get("price") or "",
        "beds": beds,
        "baths": baths,
        "posted": ad.get("timeStamp") or "",
        "url": f"{BASE}/en/ad/{ad['slug']}",
        "description": "",
        "contact": "",
        "props": {},
        "details_fetched": False,
    }


def fetch_details(item):
    """Open a single ad page and add description, phone, properties, exact date."""
    _, html = fetch(item["url"])
    data = extract_ikman_data(html)
    ad = data["adDetail"]["data"]["ad"]
    item["description"] = (ad.get("description") or "").strip()
    props = {p.get("label", p.get("key")): p.get("value") for p in ad.get("properties") or []}
    item["props"] = props
    town = (ad.get("location") or {}).get("name", "")
    district = (ad.get("area") or {}).get("name", "")
    item["location"] = ", ".join(x for x in [town, district] if x) or item["location"]
    if ad.get("adDate"):
        item["posted"] = ad["adDate"][:16].replace("T", " ")
    phones = [p.get("number") for p in (ad.get("contactCard") or {}).get("phoneNumbers") or []]
    job = ad.get("job") or {}
    phones += (job.get("apply_via") or {}).get("phone_numbers") or []
    name = (ad.get("contactCard") or {}).get("name", "")
    phones = list(dict.fromkeys(p for p in phones if p))
    item["contact"] = " / ".join(([name] if name else []) + phones)
    if item["kind"] == "job":
        item["company"] = props.get("Employer") or item["company"]
        if props.get("Salary per month"):
            item["price_text"] = props["Salary per month"]
        item["deadline"] = props.get("Application deadline") or job.get("deadline") or ""
    else:
        for label, value in props.items():
            ll = label.lower()
            if ll.startswith("bed") and value and str(value).isdigit():
                item["beds"] = int(value)
            if ll.startswith("bath") and value and str(value).isdigit():
                item["baths"] = int(value)
    item["details_fetched"] = True
    return item


def search_jobs(cfg, pages, log):
    items = []
    for kw in cfg.get("keywords") or [""]:
        ads = _search("sri-lanka", "jobs", pages, log, query=kw) or []
        log(f"ikman jobs '{kw}': {len(ads)} ads read")
        for ad in ads:
            it = _base_item(ad, "job")
            it["price_min"], it["price_max"] = parse_money(it["price_text"])
            items.append(it)
    return items


def search_housing(cfg, pages, log):
    items = []
    categories = []
    for t in cfg.get("types") or ["house", "annex", "room"]:
        c = HOUSING_CATEGORIES.get(t.strip().lower())
        if c and c not in categories:
            categories.append(c)
        elif not c:
            log(f"housing type '{t}' not recognised (use house, annex, room, apartment)")
    locations = cfg.get("locations") or ["Sri Lanka"]
    for loc in locations:
        slug = slugify(loc)
        for cat in categories:
            prices = dict(min_price=cfg.get("min_price") or 0, max_price=cfg.get("max_price") or 0)
            ads = _search(slug, cat, pages, log, **prices)
            if ads is None and slug != "sri-lanka":
                # Not an ikman location name -> search all Sri Lanka for the place name instead
                log(f"ikman: '{loc}' is not an ikman area name, searching it as a keyword instead")
                ads = _search("sri-lanka", cat, pages, log, query=loc, **prices)
            ads = ads or []
            log(f"ikman {cat} in '{loc}': {len(ads)} ads read")
            for ad in ads:
                it = _base_item(ad, "housing")
                it["category"] = {"house-rentals": "House", "room-annex-rentals": "Room / Annex",
                                  "apartment-rentals": "Apartment"}[cat]
                it["searched_area"] = loc
                it["price_min"], it["price_max"] = parse_money(it["price_text"])
                items.append(it)
    return items
