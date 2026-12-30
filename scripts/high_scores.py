"""Draw the HIGH SCORES card from live GitHub contribution data.

Usage: GITHUB_TOKEN=... python scripts/high_scores.py <login> <output.svg>
"""
import json
import os
import re
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

# The pixel fonts are already embedded in the other cards, so borrow them.
FONT_SOURCE = Path(__file__).resolve().parent.parent / "assets" / "sec-4.svg"


def graphql(query, login):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": {"login": login}}).encode(),
        headers={
            "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
            "User-Agent": "profile-high-scores",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        body = json.load(response)
    if body.get("errors"):
        raise RuntimeError(body["errors"])
    return body["data"]["user"]


def fetch_days(login):
    """Return {date: contribution count} for the account's whole history."""
    user = graphql(
        "query($login:String!){user(login:$login)"
        "{contributionsCollection{contributionYears}}}",
        login,
    )
    years = user["contributionsCollection"]["contributionYears"]
    if not years:
        return {}
    fields = " ".join(
        f'y{y}:contributionsCollection(from:"{y}-01-01T00:00:00Z",to:"{y}-12-31T23:59:59Z")'
        "{contributionCalendar{weeks{contributionDays{date contributionCount}}}}"
        for y in years
    )
    user = graphql(f"query($login:String!){{user(login:$login){{{fields}}}}}", login)
    return {
        date.fromisoformat(day["date"]): day["contributionCount"]
        for year in user.values()
        for week in year["contributionCalendar"]["weeks"]
        for day in week["contributionDays"]
    }


def summarise(days, today):
    """Return (total, first day, current streak, longest streak).

    A streak is (length, start, end). A day with no contributions yet doesn't
    break the current streak until that day is over.
    """
    active = sorted(d for d, count in days.items() if count > 0)
    streaks = []
    for day in active:
        if streaks and day - streaks[-1][2] == timedelta(days=1):
            length, start, _ = streaks[-1]
            streaks[-1] = (length + 1, start, day)
        else:
            streaks.append((1, day, day))
    none = (0, None, None)
    current = streaks[-1] if streaks and streaks[-1][2] >= today - timedelta(days=1) else none
    longest = max(streaks, key=lambda s: s[0], default=none)
    return sum(days.values()), active[0] if active else None, current, longest


def fmt(day):
    return f"{day.day} {day:%b %Y}".upper()


def span(streak):
    length, start, end = streak
    if not length:
        return "PRESS START"
    return fmt(start) if start == end else f"{fmt(start)} - {fmt(end)}"


def render(days, now):
    total, first, current, longest = summarise(days, now.date())
    fonts = re.search(r"<style>.*?</style>", FONT_SOURCE.read_text(encoding="utf-8"), re.S).group()
    panels = [
        ("TOTAL SCORE", f"{total:,}", "CONTRIBUTIONS",
         f"SINCE {fmt(first)}" if first else "PRESS START", "#3DE3FF"),
        ("CURRENT STREAK", str(current[0]), "DAY" if current[0] == 1 else "DAYS",
         span(current), "#FF3B5C"),
        ("LONGEST STREAK", str(longest[0]), "DAY" if longest[0] == 1 else "DAYS",
         span(longest), "#FFD23F"),
    ]
    ps, vt = "font-family=\"'PS',monospace\"", "font-family=\"'VT',monospace\""
    parts = []
    for i, (title, value, unit, note, color) in enumerate(panels):
        x = 34 + i * 316
        mid = x + 150
        parts.append(
            f'<rect x="{x}" y="34" width="300" height="176" fill="#0A0A18" stroke="{color}" '
            f'stroke-width="4" shape-rendering="crispEdges"/>'
            f'<text x="{mid}" y="68" text-anchor="middle" {ps} font-size="12" fill="{color}">{title}</text>'
            f'<text x="{mid}" y="126" text-anchor="middle" {ps} font-size="40" fill="#F4F1FF">{value}</text>'
            f'<text x="{mid}" y="158" text-anchor="middle" {ps} font-size="10" fill="#8A87B8">{unit}</text>'
            f'<text x="{mid}" y="190" text-anchor="middle" {vt} font-size="22" fill="#8A87B8">{note}</text>'
        )
    label = (f"High scores: {total:,} contributions, current streak {current[0]}, "
             f"longest streak {longest[0]}")
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 260" width="1000" height="260" role="img" aria-label="{label}">
{fonts}<defs><pattern id="scan" width="4" height="4" patternUnits="userSpaceOnUse"><rect width="4" height="2" fill="#000" opacity=".22"/></pattern></defs>
<rect x="2" y="2" width="996" height="256" fill="#0E0E1C" stroke="#24244A" stroke-width="4" shape-rendering="crispEdges"/><rect x="10" y="10" width="980" height="240" fill="none" stroke="#24244A" stroke-opacity=".45" stroke-width="2" shape-rendering="crispEdges"/>
{"".join(parts)}
<rect x="34" y="226" width="8" height="8" fill="#5CFF7A" shape-rendering="crispEdges"><animate attributeName="opacity" values="1;.2;1" dur="1.2s" repeatCount="indefinite"/></rect>
<text x="52" y="236" {vt} font-size="20" fill="#5CFF7A">LIVE</text>
<text x="966" y="236" text-anchor="end" {vt} font-size="20" fill="#8A87B8">LAST SYNC {fmt(now)} {now:%H:%M} UTC</text>
<rect width="1000" height="260" fill="url(#scan)" pointer-events="none"/>
</svg>
'''


if __name__ == "__main__":
    login, output = sys.argv[1:]
    svg = render(fetch_days(login), datetime.now(timezone.utc))
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(svg, encoding="utf-8")
