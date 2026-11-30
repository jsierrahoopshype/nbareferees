"""
refresh_tonight_section.py  --  keeps the SERVER-RENDERED copy of the home
page's "Most recent officiating crews" module in step with
data/tonights-crews.json, without a full local rebuild.

Why this exists: the "Update tonight's crews" workflow commits
data/tonights-crews.json every game day, and app.js swaps the newer crews in
client side. But index.html itself was only re-rendered by a full local build
(scripts/render_pages.py), so anything that reads the HTML without running
JavaScript (search engines, link previews, freshness checks) kept seeing the
day of the last full build. This script re-renders just that one <section>,
using render_pages.py's own tonight_officials_section(), so the markup is
byte-for-byte what a full build would produce for the same data.

It also keeps a per-day archive, data/crews-archive/YYYY-MM-DD.json: a copy
of each day's tonights-crews.json that had games. The live module only shows
one day; the archive is the record that every game day was captured.

What it touches, and nothing else:
  * index.html: only the <section class="tonight-anchor"> block.
  * sitemap.xml + data/sitemap-hashes.json: only the root URL's entry, and
    only if index.html's content actually changed (same hashing rule as
    render_pages.write_sitemap, so <lastmod> moves only on a real change).
  * data/crews-archive/<date>.json for the date in tonights-crews.json.

No network, stdlib only.

  python scripts/refresh_tonight_section.py
"""

import datetime
import hashlib
import json
import os
import re
import shutil
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
import render_pages as rp  # noqa: E402  (importing runs no build; main() is guarded)

REPO = rp.REPO
DATA = rp.DATA
INDEX = os.path.join(REPO, "index.html")
SITEMAP = os.path.join(REPO, "sitemap.xml")
ARCHIVE_DIR = os.path.join(DATA, "crews-archive")
ROOT_URL = rp.SITE_URL  # https://hoopsmatic.com/referees/

SECTION_RE = re.compile(r'<section class="tonight-anchor" id="tonight".*?</section>', re.S)


def page_hash(raw):
    """Same rule as render_pages.write_sitemap(): CRLF-normalised, hashed
    asset names neutralised."""
    body = rp.ASSET_REF_RE.sub(rb"assets/\1.\2", raw.replace(b"\r\n", b"\n"))
    return hashlib.sha256(body).hexdigest()


def archive_today():
    src = os.path.join(DATA, "tonights-crews.json")
    try:
        with open(src, encoding="utf-8") as f:
            tc = json.load(f)
    except (OSError, ValueError):
        return None
    date = tc.get("date") or ""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date) or not tc.get("games"):
        return None
    os.makedirs(ARCHIVE_DIR, exist_ok=True)
    dst = os.path.join(ARCHIVE_DIR, date + ".json")
    # Same guard as the workflow: never shrink a day already archived.
    if os.path.exists(dst):
        try:
            with open(dst, encoding="utf-8") as f:
                old = json.load(f)
            if len(old.get("games") or []) > len(tc["games"]):
                return date
            strip = lambda d: {k: v for k, v in d.items() if k != "generated_at"}
            if strip(old) == strip(tc):
                return date
        except (OSError, ValueError):
            pass
    shutil.copyfile(src, dst)
    return date


def main():
    archived = archive_today()
    print("Archive:", ("data/crews-archive/%s.json" % archived) if archived else "nothing to archive")

    # Populate what tg_row()/tg_team() need, exactly as render_pages.main() does.
    with open(os.path.join(DATA, "teams.json"), encoding="utf-8") as f:
        rp.TEAM_EXISTS.update(t["tricode"] for t in json.load(f))
    with open(os.path.join(DATA, "dashboard.json"), encoding="utf-8") as f:
        dashboard = json.load(f)

    new_section = rp.tonight_officials_section(dashboard)
    if not new_section:
        print("No crews to render; index.html left as is.")
        return 0

    with open(INDEX, "rb") as f:
        raw = f.read()
    html = raw.decode("utf-8")
    matches = SECTION_RE.findall(html)
    if len(matches) != 1:
        print("ERROR: expected exactly one tonight-anchor section in index.html, found %d"
              % len(matches), file=sys.stderr)
        return 1
    if matches[0] == new_section:
        print("index.html already shows these crews; nothing to change.")
        return 0

    new_raw = SECTION_RE.sub(lambda m: new_section, html, count=1).encode("utf-8")
    with open(INDEX, "wb") as f:
        f.write(new_raw)
    m = re.search(r'data-date="([^"]+)"', new_section)
    print("index.html: tonight section now dated", m.group(1) if m else "?")

    # Sitemap: move <lastmod> for the root URL only, and only on a real change.
    with open(rp.SITEMAP_HASHES, encoding="utf-8") as f:
        store_doc = json.load(f)
    urls = store_doc.get("urls", {})
    h = page_hash(new_raw)
    old = urls.get(ROOT_URL)
    if old and old.get("hash") == h:
        return 0
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    urls[ROOT_URL] = {"hash": h, "lastmod": today}
    store_doc["urls"] = urls
    with open(rp.SITEMAP_HASHES, "w", encoding="utf-8", newline="\n") as f:
        json.dump(store_doc, f, indent=1, sort_keys=True)
        f.write("\n")
    with open(SITEMAP, encoding="utf-8") as f:
        sm = f.read()
    line_re = re.compile(r"(<url><loc>%s</loc><lastmod>)[^<]*(</lastmod></url>)" % re.escape(ROOT_URL))
    sm2, n = line_re.subn(lambda mm: mm.group(1) + today + mm.group(2), sm, count=1)
    if n != 1:
        print("ERROR: root URL not found in sitemap.xml", file=sys.stderr)
        return 1
    with open(SITEMAP, "w", encoding="utf-8", newline="\n") as f:
        f.write(sm2)
    print("sitemap.xml: root <lastmod> ->", today)
    return 0


if __name__ == "__main__":
    sys.exit(main())
