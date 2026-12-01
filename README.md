# Room Finder

Daily search of **ikman.lk** and **bodim.lk** for places to rent in Sri Lanka,
saved to one Excel file (`output/rooms.xlsx`) with two sheets:

| Sheet | What's in it | Filters in `settings.yaml` |
|---|---|---|
| **Houses** | houses (and apartments if you add them) | the `houses:` section |
| **Rooms & Annexes** | rooms, annexes, boarding places / bodim | the `rooms:` section |

Each section has its own areas, rent range, bedrooms, "must mention" words
and "exclude" words. Green rows are new today.

## How it runs
GitHub Actions runs it every morning (~7:00 AM Sri Lanka time) for free and
commits the updated Excel file back here. To run it now: **Actions → Daily room
search → Run workflow**. Download the sheet from `output/rooms.xlsx`.

## Optional email
Add these repository secrets (Settings → Secrets and variables → Actions) to
get the sheet emailed each morning: `EMAIL_USER` (Gmail address),
`EMAIL_APP_PASSWORD` (a Gmail app password), `EMAIL_TO` (optional).

## Notes
- bodim.lk builds its pages with JavaScript, so it is read with a headless
  Chrome (Playwright). The run takes a few minutes longer because of that.
- Reuses the ikman.lk reader from the Listing Finder project.
