#!/usr/bin/env python3
"""Refresh the marked README sections using only public GitHub data."""

import argparse
import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen

USERNAME = "FilippoooZ"
BASE = "https://api.github.com"
ROOT = Path(__file__).resolve().parent
LIMIT = 5


def github(path, **params):
    request = Request(f"{BASE}{path}?{urlencode(params)}", headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{USERNAME}-profile-readme",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    with urlopen(request, timeout=20) as response:
        return json.load(response)


def markdown_text(value):
    text = " ".join((value or "").split())
    return re.sub(r"([\\`*_{}\[\]~!|])", r"\\\1", html.escape(text, quote=False))


def bullet(label, url, description=None):
    target = urlsplit(url)
    if target.scheme != "https" or target.netloc != "github.com" or not target.path:
        raise ValueError(f"Unexpected GitHub link for {label!r}")
    # Delimit the destination and strip characters Markdown could interpret.
    safe_url = quote(url, safe=":/%?=&#+@-._~")
    body = markdown_text(description)
    suffix = f" — {body}" if body and body.lower() != "no description" else ""
    return f"- [{markdown_text(label)}](<{safe_url}>){suffix}"


def project_lines(repositories):
    return [
        bullet(repo["name"], repo["html_url"], repo.get("description"))
        for repo in repositories
        if not (repo["private"] or repo["fork"] or repo["archived"])
        and repo["full_name"].casefold() != f"{USERNAME}/{USERNAME}".casefold()
    ][:LIMIT]


def replace_section(content, name, lines):
    start, end = f"<!-- {name}_START -->", f"<!-- {name}_END -->"
    if content.count(start) != 1 or content.count(end) != 1:
        raise ValueError(f"Expected one pair of {name} markers")
    before, _, tail = content.partition(start + "\n")
    if not tail or "\n" + end not in "\n" + tail:
        raise ValueError(f"Invalid order or layout for {name} markers")
    _, _, after = ("\n" + tail).partition("\n" + end)
    return before + start + "\n" + "\n".join(lines) + "\n" + end + after


def render(content, repos, pulls, stars):
    pull_lines = [bullet(pr["title"], pr["html_url"]) for pr in pulls[:LIMIT]]
    star_lines = [
        bullet(repo["full_name"], repo["html_url"], repo.get("description"))
        for repo in stars if not repo["private"]
    ][:LIMIT]
    for name, lines, fallback in (
        ("PUBLIC_PROJECTS", project_lines(repos), "No public projects to show yet."),
        ("RECENT_PRS", pull_lines, "No public pull requests to show yet."),
        ("RECENT_STARS", star_lines, "No public stars to show yet."),
    ):
        content = replace_section(content, name, lines or [f"_{fallback}_"])
    return content


def update(path, dry_run):
    original = path.read_text(encoding="utf-8")
    repos = github(f"/users/{USERNAME}/repos", sort="pushed", direction="desc", per_page=100)
    pulls = github("/search/issues", q=f"is:pr is:public author:{USERNAME}",
                   sort="created", order="desc", per_page=LIMIT)
    if pulls["incomplete_results"]:
        raise ValueError("GitHub returned an incomplete pull request search")
    stars = github(f"/users/{USERNAME}/starred", sort="created", direction="desc", per_page=LIMIT)
    updated = render(original, repos, pulls["items"], stars)
    if dry_run:
        sys.stdout.write(updated)
    elif updated != original:
        path.write_text(updated, encoding="utf-8")
        print("Updated README.md.")
    else:
        print("README.md is up to date.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Print without writing")
    parser.add_argument("--readme", type=Path, default=ROOT / "README.md")
    args = parser.parse_args()
    try:
        update(args.readme, args.dry_run)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Could not update README: {error}\n")


if __name__ == "__main__":
    main()
