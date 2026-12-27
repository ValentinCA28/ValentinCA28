#!/usr/bin/env python3
"""Refresh the contribution figures between the stats markers of README.md.

Only reads what any visitor can see: the yearly total, and the anonymous count
of private contributions that the profile owner chose to share. When GitHub does
not answer or returns nothing usable, README.md keeps its last known figures.
"""
import json
import os
import re
import sys
import urllib.request

START, END = "<!-- stats:start -->", "<!-- stats:end -->"
QUERY = """query($login: String!) { user(login: $login) { contributionsCollection {
  restrictedContributionsCount contributionCalendar { totalContributions } } } }"""


def fetch(login, token):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        collection = json.load(response)["data"]["user"]["contributionsCollection"]
    return collection["contributionCalendar"]["totalContributions"], collection["restrictedContributionsCount"]


def render(total, private):
    # HTML tags, not Markdown: GitHub does not parse Markdown on a line that starts with a comment
    text = f"<b>{total:,} contributions</b> en un an".replace(",", "\u00a0")
    if private:
        text += f", dont <b>{round(100 * private / total)}\u00a0% en privé</b>"
    return text


def replace(readme, text):
    pattern = re.compile(re.escape(START) + ".*?" + re.escape(END), re.S)
    updated, count = pattern.subn(lambda _: START + text + END, readme)
    if count != 1:
        raise ValueError(f"expected one stats block in README.md, found {count}")
    return updated


def main():
    try:
        total, private = fetch(os.environ["USERNAME"], os.environ["GITHUB_TOKEN"])
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"::warning::contribution figures not refreshed: {error!r}")
        return
    if not total:
        print("::warning::GitHub returned no contributions, figures kept")
        return
    with open("README.md", encoding="utf-8") as file:
        readme = file.read()
    with open("README.md", "w", encoding="utf-8") as file:
        file.write(replace(readme, render(total, private)))


if __name__ == "__main__":
    sys.exit(main())
