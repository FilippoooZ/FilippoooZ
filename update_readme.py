#!/usr/bin/env python3
"""Refresh the marked README sections using only public GitHub data."""

import argparse
import html
import json
import os
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen

USERNAME = "FilippoooZ"
BASE = "https://api.github.com"
ROOT = Path(__file__).resolve().parent
LIMIT = 3


def github(path, **params):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{USERNAME}-profile-readme",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    # The runner token avoids the low, shared anonymous quota; endpoints and filters stay public.
    if token := os.getenv("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    request = Request(f"{BASE}{path}?{urlencode(params)}", headers=headers)
    with urlopen(request, timeout=20) as response:
        return json.load(response)


def markdown_text(value):
    # Keep letters and accents, but drop pictographs, joiners and emoji selectors.
    clean = "".join(
        char for char in (value or "")
        if unicodedata.category(char) not in {"So", "Cf"}
        and char not in "\ufe0e\ufe0f\u20e3"
    )
    text = " ".join(clean.split())
    return re.sub(r"([\\`*_{}\[\]~!|])", r"\\\1", html.escape(text, quote=False))


def bullet(label, url, fallback="Repository"):
    target = urlsplit(url)
    if target.scheme != "https" or target.netloc != "github.com" or not target.path:
        raise ValueError(f"Unexpected GitHub link for {label!r}")
    # Delimit the destination and strip characters Markdown could interpret.
    safe_url = quote(url, safe=":/%?=&#+@-._~")
    return f"- [{markdown_text(label) or fallback}](<{safe_url}>)"


def project_lines(repositories):
    projects = [
        repo for repo in repositories
        if not (repo["private"] or repo["fork"] or repo["archived"])
        and repo["full_name"].casefold() != f"{USERNAME}/{USERNAME}".casefold()
    ]
    return [bullet(repo["name"], repo["html_url"]) for repo in projects[:LIMIT]]


def replace_section(content, name, lines):
    start, end = f"<!-- {name}_START -->", f"<!-- {name}_END -->"
    if content.count(start) != 1 or content.count(end) != 1:
        raise ValueError(f"Expected one pair of {name} markers")
    existing = content.splitlines(keepends=True)
    try:
        first = existing.index(start + "\n")
        last = next(i for i, line in enumerate(existing) if line.rstrip("\n") == end)
    except (ValueError, StopIteration) as error:
        raise ValueError(f"Invalid layout for {name} markers") from error
    if first >= last:
        raise ValueError(f"Invalid order for {name} markers")
    return "".join(existing[:first + 1] + [line + "\n" for line in lines] + existing[last:])


def render(content, repos, pulls, stars=()):
    sections = []
    projects = project_lines(repos)
    changes = [bullet(pr["title"], pr["html_url"], "Pull request") for pr in pulls[:LIMIT]]
    if projects:
        sections.extend(["", "### Recent projects", "", *projects])
    if changes:
        sections.extend(["", "### Recent pull requests", "", *changes])
    starred = [
        bullet(repo["full_name"], repo["html_url"])
        for repo in stars if not repo["private"]
    ][:LIMIT]
    if starred:
        sections.extend(["", "### Recently starred", "", *starred])
    if sections:
        sections.append("")
    return replace_section(content, "PUBLIC_ACTIVITY", sections)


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
