#!/usr/bin/env python3
"""Add the movies from the Letterboxd diary that are missing in the movies page."""

import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

# The diary page rejects scripts (HTTP 403), the RSS feed has the latest entries.
FEED_URL = "https://letterboxd.com/boozec/rss/"
MOVIES_FILE = Path(__file__).resolve().parents[2] / "content/movies/_index.md"
NS = {"l": "https://letterboxd.com"}

MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
YEAR_RE = re.compile(r"^## \\#\\# (\d{4})")
ENTRY_RE = re.compile(r"^### \[(.*)\]\((.*?)\).*`([a-z]{3}), (\d{1,2})[a-z]{2}`")
SLUG_RE = re.compile(r"/film/([^/]+)")


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "diary-sync/1.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def diary():
    """Return the diary entries of the feed, oldest first."""
    entries = []
    for item in ET.fromstring(fetch(FEED_URL)).iter("item"):
        watched = item.findtext("l:watchedDate", namespaces=NS)
        if not watched:  # lists and other activities
            continue
        slug = SLUG_RE.search(item.findtext("link")).group(1)
        entries.append(
            {
                "title": item.findtext("l:filmTitle", namespaces=NS),
                "date": date.fromisoformat(watched),
                "slug": slug,
            }
        )
    # The feed is newest first: reverse it to keep the order within a day.
    return sorted(reversed(entries), key=lambda e: e["date"])


def parse(lines):
    """Return the movies already in the file, as (slug or title, watch date)."""
    seen, year = set(), None
    for line in lines:
        if match := YEAR_RE.match(line):
            year = int(match.group(1))
        elif year and (match := ENTRY_RE.match(line)):
            title, url, month, day = match.groups()
            watched = date(year, MONTHS.index(month) + 1, int(day))
            seen.add((title.casefold(), watched))
            if found := SLUG_RE.search(url):
                seen.add((found.group(1), watched))
    return seen


def format_entry(title, slug, watched):
    day = watched.day
    suffix = "th" if 11 <= day <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")
    title = title.replace("[", "\\[").replace("]", "\\]")
    return (
        f"### [{title}](https://letterboxd.com/film/{slug}/) &middot; "
        f"`{MONTHS[watched.month - 1]}, {day}{suffix}`"
    )


def insert(lines, entry, watched):
    """Insert the entry in its year section, keeping the newest on top."""
    year = None
    for index, line in enumerate(lines):
        if match := YEAR_RE.match(line):
            if year == watched.year:  # older than the whole section
                lines[index:index] = [entry, ""]
                return
            year = int(match.group(1))
            if year < watched.year:  # new year, the section does not exist yet
                lines[index:index] = [f"## \\#\\# {watched.year}", "", entry, ""]
                return
        elif year == watched.year and (match := ENTRY_RE.match(line)):
            *_, month, day = match.groups()
            if (MONTHS.index(month) + 1, int(day)) <= (watched.month, watched.day):
                lines[index:index] = [entry, ""]
                return
    if year != watched.year:
        lines += ["", f"## \\#\\# {watched.year}"]
    lines += ["", entry]


def main():
    lines = MOVIES_FILE.read_text(encoding="utf-8").splitlines()
    seen = parse(lines)
    for movie in diary():
        title, slug, watched = movie["title"], movie["slug"], movie["date"]
        if (title.casefold(), watched) in seen or (slug, watched) in seen:
            continue
        insert(lines, format_entry(title, slug, watched), watched)
        seen.add((slug, watched))
        print(f"Added {title} ({watched})")

    MOVIES_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
