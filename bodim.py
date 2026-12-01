"""bodim.lk reader (rooms / annexes / houses / apartments for rent).

bodim.lk builds its ad list with JavaScript, so we open it in a headless
Chrome (Playwright) and read the page the same way a visitor would:
  1. open https://bodim.lk/?category=Room   (filters live in the URL)
  2. scroll until no more ads appear
  3. click each ad card to open its popup and read description + phone
"""
import re
from urllib.parse import urlencode

from .common import contains_any, parse_money

BASE = "https://bodim.lk"

# Our type names -> bodim.lk category names
CATEGORIES = {"room": "Room", "annex": "Annex", "house": "House", "apartment": "Apartment"}

READ_CARDS_JS = """
() => Array.from(document.querySelectorAll('main article')).map((a, i) => {
  const ps = a.querySelectorAll('p');
  const h = a.querySelector('h3, h2');
  const metaBox = h ? h.nextElementSibling : null;
  const meta = metaBox ? Array.from(metaBox.children).map(e => e.innerText.trim()) : [];
  return {
    index: i,
    category: ps.length ? ps[0].innerText.trim() : '',
    title: h ? h.innerText.trim() : '',
    location: meta[0] || '',
    posted: meta[1] || '',
    price: meta.find(t => /^Rs/i.test(t)) || meta[2] || '',
  };
})
"""

READ_DIALOG_JS = """
() => {
  const d = document.querySelector('[role=dialog], dialog[open]');
  if (!d) return null;
  const link = d.querySelector('a[href*="/product/"]');
  const tels = Array.from(d.querySelectorAll('a[href^="tel:"]')).map(a => a.getAttribute('href').slice(4));
  // Description = the longest paragraph in the popup
  let desc = '';
  d.querySelectorAll('p').forEach(p => { const t = p.innerText.trim(); if (t.length > desc.length) desc = t; });
  return {
    href: link ? link.getAttribute('href') : '',
    phones: tels,
    description: desc,
  };
}
"""


def _load_all_cards(page, max_ads, log):
    last = -1
    for _ in range(40):
        count = page.locator("main article").count()
        if count == last or count >= max_ads:
            break
        last = count
        page.mouse.wheel(0, 20000)
        more = page.get_by_role("button", name=re.compile(r"(load|show|view) more", re.I))
        if more.count():
            try:
                more.first.click(timeout=3000)
            except Exception:
                pass
        page.wait_for_timeout(1500)


def search(cfg, group, log, fetch_details=True, max_ads=150):
    """Return a list of items for one group ('houses' or 'rooms')."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        log("bodim.lk: Playwright not installed - skipped")
        return []

    cats = []
    for t in cfg.get("types") or []:
        c = CATEGORIES.get(t.strip().lower())
        if c and c not in cats:
            cats.append(c)
    districts = cfg.get("bodim_districts") or [""]
    locations = cfg.get("locations") or []
    items = {}

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(locale="en-US")
        for cat in cats:
            for district in districts:
                params = {"category": cat}
                if district:
                    params["district"] = district
                url = f"{BASE}/?{urlencode(params)}"
                try:
                    page.goto(url, wait_until="domcontentloaded", timeout=45000)
                    page.wait_for_selector("main article", timeout=25000)
                except Exception as e:
                    log(f"bodim.lk {cat} {district or 'all'}: no ads loaded ({type(e).__name__})")
                    continue
                _load_all_cards(page, max_ads, log)
                cards = page.evaluate(READ_CARDS_JS)
                log(f"bodim.lk {cat} {district or 'all districts'}: {len(cards)} ads read")
                for card in cards:
                    # Location filter (bodim shows "District, Town")
                    if locations and not contains_any(card["location"] + " " + card["title"], locations):
                        continue
                    it = {
                        "source": "bodim.lk",
                        "kind": "housing",
                        "group": group,
                        "title": card["title"],
                        "company": "",
                        "category": cat,
                        "bodim_category": cat,
                        "location": card["location"],
                        "price_text": card["price"],
                        "beds": None,
                        "baths": None,
                        "posted": card["posted"],
                        "url": url,
                        "description": "",
                        "contact": "",
                        "props": {"Type": cat},
                        "details_fetched": False,
                    }
                    it["price_min"], it["price_max"] = parse_money(it["price_text"])
                    if fetch_details:
                        try:
                            page.locator("main article").nth(card["index"]).click(timeout=5000)
                            page.wait_for_selector("[role=dialog], dialog[open]", timeout=8000)
                            page.wait_for_timeout(400)
                            det = page.evaluate(READ_DIALOG_JS) or {}
                            if det.get("href"):
                                it["url"] = BASE + det["href"] if det["href"].startswith("/") else det["href"]
                            it["description"] = det.get("description", "")
                            it["contact"] = " / ".join(dict.fromkeys(det.get("phones") or []))
                            it["details_fetched"] = True
                            m = re.search(r"(\d+)\s*(?:bed|br\b|bedroom)", it["description"], re.I)
                            if m:
                                it["beds"] = int(m.group(1))
                        except Exception as e:
                            log(f"bodim.lk: could not open '{card['title']}': {type(e).__name__}")
                        finally:
                            page.keyboard.press("Escape")
                            close = page.get_by_role("button", name="Close")
                            if close.count():
                                try:
                                    close.first.click(timeout=2000)
                                except Exception:
                                    pass
                            page.wait_for_timeout(300)
                    key_src = it["url"] if "/product/" in it["url"] else f"{cat}|{it['title']}|{it['location']}|{it['price_text']}"
                    it["key"] = f"bodim:{key_src.rsplit('/', 1)[-1] if '/product/' in key_src else key_src}"
                    items.setdefault(it["key"], it)
        browser.close()
    return list(items.values())
