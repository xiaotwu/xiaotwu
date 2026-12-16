"""Refresh the pinned projects, contribution garden and Minesweeper from public GitHub data."""

import argparse
import json
import os
import re
import subprocess
from datetime import date, datetime, timedelta, timezone
from html import escape
from html.parser import HTMLParser
from itertools import cycle
from pathlib import Path
from urllib.request import Request, urlopen

import rhine_lab

ACCOUNT = "xiaotwu"
ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
PLANTS = (20, "bell"), (27, "leaf"), (48, "berry"), (34, "rose"), (41, "daisy")
MARKERS = "<!-- projects:start -->", "<!-- projects:end -->"


def download(url, accept):
    headers = {"User-Agent": "xiaotwu-profile-activity", "Accept": accept}
    token = os.environ.get("GITHUB_TOKEN")
    if token and url.startswith("https://api.github.com/"):
        headers["Authorization"] = f"Bearer {token}"
    with urlopen(Request(url, headers=headers), timeout=25) as response:
        body = response.read(2_000_001)
    if len(body) > 2_000_000:
        raise ValueError("GitHub response exceeded the expected size.")
    return body


class ContributionCalendar(HTMLParser):
    """Read the day and intensity from GitHub's public calendar cells."""

    def __init__(self):
        super().__init__()
        self.levels = {}

    def handle_starttag(self, tag, attributes):
        if tag != "td":
            return
        attributes = dict(attributes)
        if "data-date" not in attributes or "data-level" not in attributes:
            return
        day = date.fromisoformat(attributes["data-date"])
        level = int(attributes["data-level"])
        if day in self.levels or not 0 <= level <= 4:
            raise ValueError("GitHub returned an unexpected contribution cell.")
        self.levels[day] = level


def public_calendar(today):
    # Fetch anonymously so the graph follows what visitors can see on the profile.
    url = f"https://github.com/users/{ACCOUNT}/contributions"
    parser = ContributionCalendar()
    parser.feed(download(url, "text/html").decode())
    parser.close()
    start = today - timedelta(days=364)
    days = [start + timedelta(days=offset) for offset in range(365)]
    if not all(day in parser.levels for day in days):
        raise ValueError("GitHub's public contribution calendar is incomplete.")
    return {day: parser.levels[day] for day in days}


class PinnedRepositories(HTMLParser):
    """Read the pinned repositories, in order, from the public profile page."""

    def __init__(self):
        super().__init__()
        self.names = []

    def handle_starttag(self, tag, attributes):
        attributes = dict(attributes)
        if tag == "a" and '"PINNED_REPO"' in (attributes.get("data-hydro-click") or ""):
            name = attributes.get("href", "").strip("/")
            if re.fullmatch(r"[\w.-]+/[\w.-]+", name) and name not in self.names:
                self.names.append(name)


def api(path):
    return json.loads(download(f"https://api.github.com/{path}", "application/vnd.github+json"))


def public_projects():
    """Return the pinned repositories, or the latest active ones when nothing is pinned."""
    parser = PinnedRepositories()
    parser.feed(download(f"https://github.com/{ACCOUNT}", "text/html").decode())
    parser.close()
    if parser.names:
        return [api(f"repos/{name}") for name in parser.names]
    print("No pinned repositories found; using the most recently updated ones.")
    recent = api(f"users/{ACCOUNT}/repos?sort=pushed&per_page=100")
    return [
        project for project in recent
        if not project["fork"] and not project["archived"] and project["name"] != ACCOUNT
    ][:6]


def card_sides(count):
    """Pair the cards into rows; a last card without a partner fills its row."""
    return [
        "full" if number == count - 1 and count % 2 else ("left", "right")[number % 2]
        for number in range(count)
    ]


def project_links(projects):
    """Link each card. Paired cards touch in the markup, so a row is exactly full width."""
    rows = []
    for number, (project, side) in enumerate(zip(projects, card_sides(len(projects))), 1):
        card = f"./assets/project-{number}"
        link = (
            f'<a href="{escape(project["html_url"])}"><picture>'
            f'<source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="{card}-narrow-dark.svg">'
            f'<source media="(max-width: 600px)" srcset="{card}-narrow-light.svg">'
            f'<source media="(prefers-color-scheme: dark)" srcset="{card}-wide-dark.svg">'
            f'<img src="{card}-wide-light.svg" width="{100 if side == "full" else 50}%" alt="{escape(project["name"])}">'
            "</picture></a>"
        )
        if side == "right":
            rows[-1] += link
        else:
            rows.append(link)
    return "\n\n".join(f'<p align="center">{row}</p>' for row in rows)


def play_minesweeper(days, arcade_module):
    renderer = ROOT / "scripts" / "render_minesweeper.mjs"
    arcade_module = arcade_module.resolve()
    result = subprocess.run(
        [
            "node", "--permission", f"--allow-fs-read={renderer}",
            f"--allow-fs-read={arcade_module}", str(renderer), str(arcade_module),
        ],
        input=json.dumps({day.isoformat(): level for day, level in days.items()}),
        text=True, stdout=subprocess.PIPE, check=True, timeout=45,
        env={"PATH": os.environ["PATH"], "TZ": "UTC"},
    )
    image = json.loads(result.stdout)["dark"]
    if len(image.encode("utf-8")) > 2_000_000:
        raise ValueError("The Minesweeper SVG is too large.")
    if "<animateTransform" not in image:
        raise ValueError("The Minesweeper SVG is missing its animation.")
    return image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cjk-font", type=Path, required=True, help="Path to the pinned Noto Serif SC font.")
    parser.add_argument("--arcade-module", type=Path, required=True, help="Path to the pinned arcade renderer.")
    parser.add_argument("--static", action="store_true", help="Also redraw the hero and skills (needs Pillow).")
    args = parser.parse_args()

    # Prepare everything before replacing the existing files.
    days = public_calendar(datetime.now(timezone.utc).date())
    game = play_minesweeper(days, args.arcade_module)
    projects = public_projects()
    readme = README.read_text(encoding="utf-8")
    start, end = MARKERS
    before, rest = readme.split(start)
    after = rest.split(end)[1]
    readme = f"{before}{start}\n{project_links(projects)}\n{end}{after}"

    # Pet projects show a companion; the others take the next plant in turn.
    supply = cycle(PLANTS)
    plants = [None if project["name"].endswith("-pets") else next(supply) for project in projects]

    images = {}
    for name, theme in rhine_lab.THEMES.items():
        for layout, narrow in (("wide", False), ("narrow", True)):
            for number, (project, plant, side) in enumerate(zip(projects, plants, card_sides(len(projects))), 1):
                images[f"project-{number}-{layout}-{name}"] = rhine_lab.project_card(
                    project, plant, theme, args.cjk_font, narrow, side)
            images[f"garden-{layout}-{name}"] = rhine_lab.garden(days, theme, narrow)
            images[f"sweep-{layout}-{name}"] = rhine_lab.sweep(game, theme, narrow)
            if args.static:
                images[f"hero-{layout}-{name}"] = rhine_lab.hero(theme, narrow)
                images[f"skills-{layout}-{name}"] = rhine_lab.skills(theme, narrow)

    for old in rhine_lab.ASSETS.glob("project-*.svg"):
        if old.stem not in images:
            old.unlink()
    for name, image in images.items():
        (rhine_lab.ASSETS / f"{name}.svg").write_text(image, encoding="utf-8")
    README.write_text(readme, encoding="utf-8")
    print(f"Refreshed {len(images)} images for {len(projects)} projects.")


if __name__ == "__main__":
    main()
