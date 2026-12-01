"""Write the results workbook."""
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HEADER_FILL = PatternFill("solid", start_color="1F3A5F")
NEW_FILL = PatternFill("solid", start_color="E3F4E1")
HEADER_FONT = Font(bold=True, color="FFFFFF")
LINK_FONT = Font(color="0563C1", underline="single")


def _props_text(item, skip=()):
    return "; ".join(f"{k}: {v}" for k, v in (item.get("props") or {}).items()
                     if v and k not in skip)


# (name, width, value function, visible?)
# The visible columns come first; the rest are kept but hidden
# (right-click the column headers > Unhide to see them).
HOUSING_COLUMNS = [
    ("Found on", 11, lambda i, t: i["first_seen"], True),
    ("Site", 10, lambda i, t: i["source"], True),
    ("Title", 40, lambda i, t: i["title"], True),
    ("Location", 22, lambda i, t: i.get("location", ""), True),
    ("Rent (Rs)", 12, lambda i, t: i.get("price_min"), True),
    ("Posted", 17, lambda i, t: i.get("posted", ""), True),
    ("Description", 70, lambda i, t: (i.get("description") or "")[:3000], True),
    ("Link", 10, lambda i, t: i["url"], True),
    ("New?", 7, lambda i, t: "NEW" if i["first_seen"] == t else "", False),
    ("Type", 13, lambda i, t: i.get("category", ""), False),
    ("Price as shown", 20, lambda i, t: i.get("price_text", ""), False),
    ("Beds", 6, lambda i, t: i.get("beds"), False),
    ("Baths", 6, lambda i, t: i.get("baths"), False),
    ("Contact", 28, lambda i, t: i.get("contact", ""), False),
    ("Other details", 40, lambda i, t: _props_text(i, ("Beds", "Baths", "Bedrooms", "Bathrooms")), False),
]


def _sheet(wb, title, columns, items, today):
    ws = wb.create_sheet(title)
    for c, (name, width, _, visible) in enumerate(columns, 1):
        cell = ws.cell(row=1, column=c, value=name)
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        dim = ws.column_dimensions[get_column_letter(c)]
        dim.width = width
        dim.hidden = not visible
    ws.row_dimensions[1].height = 30
    items = sorted(items, key=lambda i: (i["first_seen"], i.get("posted", "")), reverse=True)
    for r, item in enumerate(items, 2):
        is_new = item["first_seen"] == today
        for c, (name, _, fn, _visible) in enumerate(columns, 1):
            value = fn(item, today)
            cell = ws.cell(row=r, column=c, value=value if value not in (None, "") else None)
            cell.alignment = Alignment(vertical="top", wrap_text=name in ("Description", "Other details", "Job title", "Title"))
            if name == "Link":
                cell.value = "Open"
                cell.hyperlink = item["url"]
                cell.font = LINK_FONT
            if name == "Rent (Rs)" and isinstance(value, int):
                cell.number_format = "#,##0"
            if is_new:
                cell.fill = NEW_FILL
        ws.row_dimensions[r].height = 45
    ws.freeze_panes = "D2"  # keep Found on / Site / Title in view
    ws.auto_filter.ref = f"A1:{get_column_letter(len(columns))}{max(len(items) + 1, 1)}"
    return ws


SHEETS = (("houses", "Houses"), ("rooms", "Rooms & Annexes"))


def write_workbook(path, results, today, run_log, settings):
    wb = Workbook()
    wb.remove(wb.active)
    for group, title in SHEETS:
        if (settings.get(group) or {}).get("enabled", True):
            _sheet(wb, title, HOUSING_COLUMNS, results.get(group, []), today)
    info = wb.create_sheet("Run info")
    info.column_dimensions["A"].width = 110
    lines = [f"Last run: {today}"]
    for group, title in SHEETS:
        items = results.get(group, [])
        new = sum(1 for i in items if i["first_seen"] == today)
        lines.append(f"New {title.lower()} today: {new}   (total on sheet: {len(items)})")
    lines += ["Green rows = found today. Use the filter arrows in the header row to sort/filter.",
              "", "Run log:"] + run_log
    for r, line in enumerate(lines, 1):
        info.cell(row=r, column=1, value=line)
    info["A1"].font = Font(bold=True, size=13)
    wb.save(path)
