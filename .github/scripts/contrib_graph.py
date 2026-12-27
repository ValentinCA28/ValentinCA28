#!/usr/bin/env python3
"""Draw the yearly contribution calendar as an animated isometric SVG.

Usage: contrib_graph.py OUTPUT.svg [--theme green|cyan] [--data response.json]
Without --data, the calendar is read from the GitHub GraphQL API with the
USERNAME and GITHUB_TOKEN environment variables.
"""
import argparse
import json
import math
import os
import urllib.request
from datetime import date

QUERY = """query($login: String!) { user(login: $login) { contributionsCollection {
  restrictedContributionsCount contributionCalendar { totalContributions
    weeks { contributionDays { date weekday contributionCount } } } } } }"""

MONTHS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
DAYS = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]

# One hue per theme, dark to light: the brighter the bar, the busier the day
THEMES = {
    "green": ["#14532d", "#15803d", "#22b455", "#39d353", "#7ff0a0", "#d5ffe0"],
    "cyan": ["#164e63", "#0e7490", "#0899b5", "#06b6d4", "#67e8f9", "#d5fbff"],
}
BG_TOP, BG_BOTTOM, BORDER = "#111823", "#0a0e14", "#263040"
FLOOR, INK, MUTED = "#1b2330", "#f0f6fc", "#8b98a9"

WIDTH, HEIGHT = 1280, 720
WEEK, DAY = (19.6, 7.4), (-13.0, 9.2)  # screen vectors of one week and one day
ORIGIN = (152, 186)
CELL = 0.84  # share of a cell covered by its bar, the rest is the gap
MAX_BAR = 158


def fetch(login, token):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)


def spaced(number):
    return f"{number:,}".replace(",", "\u202f")


def shade(color, factor):
    return "#" + "".join(f"{round(int(color[i:i + 2], 16) * factor):02x}" for i in (1, 3, 5))


def longest_streak(counts):
    best = run = 0
    for count in counts:
        run = run + 1 if count else 0
        best = max(best, run)
    return best


def project(week, day):
    return (ORIGIN[0] + week * WEEK[0] + day * DAY[0], ORIGIN[1] + week * WEEK[1] + day * DAY[1])


def bar(week, day, count, peak, levels):
    x, y = project(week, day)
    ux, uy, vx, vy = (CELL * value for value in (*WEEK, *DAY))
    top = f"M0 0l{ux:.2f} {uy:.2f}l{vx:.2f} {vy:.2f}l{-ux:.2f} {-uy:.2f}z"
    if not count:
        return f'<path transform="translate({x:.1f} {y:.1f})" d="{top}" fill="{FLOOR}"/>'
    # Square root scale: quiet days stay visible next to the busiest ones
    ratio = math.sqrt(count / peak)
    height = 5 + ratio * MAX_BAR
    level = min(levels - 1, int(ratio * levels))
    # Each side is a plain rectangle in a skewed frame, so it can grow with scaleY
    return (
        f'<g transform="translate({x:.1f} {y:.1f})" style="--h:{height:.1f}px;--d:{week * 0.035 + day * 0.02:.2f}s">'
        f'<g transform="matrix({ux:.2f} {uy:.2f} 0 1 {vx:.2f} {vy:.2f})">'
        f'<rect class="s" y="{-height:.1f}" width="1" height="{height:.1f}" fill="url(#l{level})"/></g>'
        f'<g transform="matrix({vx:.2f} {vy:.2f} 0 1 {ux:.2f} {uy:.2f})">'
        f'<rect class="s" y="{-height:.1f}" width="1" height="{height:.1f}" fill="url(#r{level})"/></g>'
        f'<g transform="translate(0 {-height:.1f})"><path class="t" d="{top}" fill="url(#t{level})"/></g></g>'
    )


def text(x, y, content, size, fill=INK, weight=400, anchor="start", extra=""):
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" font-weight="{weight}" '
            f'text-anchor="{anchor}"{extra}>{content}</text>')


def draw(collection, theme):
    ramp = THEMES[theme]
    calendar = collection["contributionCalendar"]
    days = [(week, item["weekday"], date.fromisoformat(item["date"]), item["contributionCount"])
            for week, block in enumerate(calendar["weeks"]) for item in block["contributionDays"]]
    total, private = calendar["totalContributions"], collection["restrictedContributionsCount"]
    counts = [item[3] for item in days]
    peak = max(counts)
    if not peak:
        raise ValueError("no contributions to draw")

    defs = [f'<linearGradient id="bg" x2="0" y2="1"><stop stop-color="{BG_TOP}"/>'
            f'<stop offset="1" stop-color="{BG_BOTTOM}"/></linearGradient>',
            f'<radialGradient id="halo"><stop stop-color="{ramp[3]}" stop-opacity=".17"/>'
            f'<stop offset="1" stop-color="{ramp[3]}" stop-opacity="0"/></radialGradient>']
    for i, color in enumerate(ramp):
        lit = ramp[min(i + 1, len(ramp) - 1)]
        for name, start, end in (("t", lit, color), ("l", shade(color, .82), shade(color, .30)),
                                 ("r", shade(color, .58), shade(color, .18))):
            direction = "" if name == "t" else ' x2="0" y2="1"'
            defs.append(f'<linearGradient id="{name}{i}"{direction}><stop stop-color="{start}"/>'
                        f'<stop offset="1" stop-color="{end}"/></linearGradient>')

    # Far to near, so that front bars cover the ones behind
    bars = "".join(bar(week, day, count, peak, len(ramp)) for week, day, _, count in days)

    # Month names lie along the front edge of the calendar
    labels, previous = [], None
    length = math.hypot(*WEEK)
    for week, day, when, _ in days:
        if when.month != previous and when.day <= 7:
            x, y = project(week, 8.6)
            labels.append(f'<g transform="matrix({WEEK[0] / length:.3f} {WEEK[1] / length:.3f} 0 1 {x:.1f} {y:.1f})">'
                          + text(0, 0, MONTHS[when.month - 1], 19, MUTED) + "</g>")
            previous = when.month

    # Callout on the busiest day
    week, day, when, _ = max(days, key=lambda item: item[3])
    x, y = project(week + CELL / 2, day + CELL / 2)
    y -= 5 + MAX_BAR
    middle = min(max(x, 150), WIDTH - 156)  # keep the caption inside the card
    callout = (f'<g class="f"><path d="M{x:.1f} {y - 6:.1f}v-26" stroke="{MUTED}"/>'
               + text(f"{middle:.1f}", f"{y - 62:.1f}", f"{peak} contributions", 20, INK, 600, "middle")
               + text(f"{middle:.1f}", f"{y - 39:.1f}", f"record, le {when.day} {MONTHS[when.month - 1]}", 18, MUTED, 400, "middle")
               + "</g>")

    # Headline figures, top right
    right = WIDTH - 56
    header = (text(right, 106, spaced(total), 76, INK, 700, "end", ' letter-spacing="-2"')
              + text(right, 136, "contributions sur un an", 22, MUTED, 400, "end"))
    figures = [(f"{sum(1 for c in counts if c)}", "jours actifs"), (f"{longest_streak(counts)} j", "d'affilée")]
    if private:
        figures.insert(0, (f"{round(100 * private / total)}\u202f%", "en privé"))
    for i, (value, label) in enumerate(reversed(figures)):
        header += (text(right - i * 172, 194, value, 32, INK, 600, "end")
                   + text(right - i * 172, 220, label, 19, MUTED, 400, "end"))

    # Totals per weekday, bottom left
    weekdays = [0] * 7
    for _, _, current, count in days:
        weekdays[current.weekday()] += count
    rhythm = text(56, 468, "Contributions par jour", 20, INK, 600)
    for i, value in enumerate(weekdays):
        y = 502 + i * 28
        width = max(4, 180 * value / max(weekdays))
        rhythm += (text(56, y + 7, DAYS[i], 19, MUTED)
                   + f'<rect x="164" y="{y - 6}" width="{width:.1f}" height="12" rx="4" fill="{ramp[3]}"/>'
                   + text(f"{164 + width + 10:.1f}", y + 7, spaced(value), 18, INK))

    # Color key, bottom right
    key = text(right - 188, 678, "Moins", 18, MUTED, 400, "end")
    for i, color in enumerate([FLOOR, *ramp]):
        key += f'<rect x="{right - 178 + i * 18}" y="664" width="14" height="14" rx="3" fill="{color}"/>'
    key += text(right, 678, "Plus", 18, MUTED, 400, "end")

    summary = f"{spaced(total)} contributions sur un an, record de {peak} le {when.day} {MONTHS[when.month - 1]}"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" width="{WIDTH}" height="{HEIGHT}" role="img" aria-label="{summary}">
<style>
text{{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans",Helvetica,Arial,sans-serif}}
.s{{animation:grow 12s cubic-bezier(.2,.8,.2,1) var(--d) infinite backwards}}
.t{{animation:rise 12s cubic-bezier(.2,.8,.2,1) var(--d) infinite backwards}}
.f{{animation:show 12s ease-out 1.9s infinite backwards}}
@keyframes grow{{0%,100%{{transform:scaleY(0)}}14%,92%{{transform:none}}}}
@keyframes rise{{0%,100%{{transform:translateY(var(--h))}}14%,92%{{transform:none}}}}
@keyframes show{{0%,78%,100%{{opacity:0}}6%,74%{{opacity:1}}}}
@media (prefers-reduced-motion:reduce){{.s,.t,.f{{animation:none}}}}
</style>
<defs>{"".join(defs)}</defs>
<rect x=".5" y=".5" width="{WIDTH - 1}" height="{HEIGHT - 1}" rx="20" fill="url(#bg)" stroke="{BORDER}"/>
<ellipse cx="690" cy="420" rx="600" ry="270" fill="url(#halo)"/>
{bars}
{"".join(labels)}
{callout}
{header}
{rhythm}
{key}
</svg>
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output")
    parser.add_argument("--theme", choices=THEMES, default="green")
    parser.add_argument("--data", help="saved GraphQL response, instead of calling the API")
    args = parser.parse_args()
    if args.data:
        with open(args.data, encoding="utf-8") as file:
            response = json.load(file)
    else:
        response = fetch(os.environ["USERNAME"], os.environ["GITHUB_TOKEN"])
    svg = draw(response["data"]["user"]["contributionsCollection"], args.theme)
    with open(args.output, "w", encoding="utf-8") as file:
        file.write(svg)


if __name__ == "__main__":
    main()
