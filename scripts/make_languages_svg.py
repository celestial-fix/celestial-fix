#!/usr/bin/env python3
"""Aggregate GitHub language bytes and render assets/languages.svg."""

from __future__ import annotations

import collections
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

SKIP = {
    "Jupyter Notebook",
    "Makefile",
    "Roff",
    "Objective-C",
    "VimSnippet",
    "PLpgSQL",
    "Dockerfile",
    "Shell",
    "CSS",
    "HTML",
    "PowerShell",
}

COLORS = {
    "Rust": "#dea584",
    "TypeScript": "#3178c6",
    "C": "#555555",
    "C++": "#f34b7d",
    "JavaScript": "#f1e05a",
    "Python": "#3572A5",
    "Astro": "#ff5a03",
}

W = 400
BX = 25
BW = W - 50
HEADER_ACCOUNTS = "celestial-fix · pandaero"
OUTPUT = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets", "languages.svg")

ACCOUNTS = (
    ("pandaero", "PANDAERO_TOKEN"),
    ("celestial-fix", "CELESTIAL_FIX_TOKEN"),
)


def api_get(url: str, token: str | None) -> tuple[int, bytes]:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "celestial-fix-languages-chart",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def paginate(url: str, token: str | None) -> tuple[list[dict], bool]:
    """Return (items, ok). ok is False on unrecoverable HTTP failure."""
    items: list[dict] = []
    page = 1
    while True:
        sep = "&" if "?" in url else "?"
        status, body = api_get(f"{url}{sep}per_page=100&page={page}", token)
        if status != 200:
            return items, False
        chunk = json.loads(body.decode())
        if not chunk:
            break
        items.extend(chunk)
        if len(chunk) < 100:
            break
        page += 1
    return items, True


def list_owned_repos(login: str, token: str | None) -> tuple[list[dict], bool]:
    if token:
        repos, ok = paginate(
            "https://api.github.com/user/repos?affiliation=owner",
            token,
        )
        if not ok:
            return [], False
        return [
            r
            for r in repos
            if not r.get("fork") and r.get("owner", {}).get("login") == login
        ], True
    repos, ok = paginate(
        f"https://api.github.com/users/{urllib.parse.quote(login)}/repos",
        None,
    )
    if not ok:
        return [], False
    return [
        r for r in repos if not r.get("fork") and r.get("owner", {}).get("login") == login
    ], True


def repo_languages(full_name: str, token: str | None) -> dict[str, int] | None:
    status, body = api_get(f"https://api.github.com/repos/{full_name}/languages", token)
    if status != 200:
        return None
    return json.loads(body.decode())


def render_svg(top: list[tuple[str, int]]) -> str:
    s = sum(v for _, v in top)
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="165" viewBox="0 0 {W} 165" font-family="Segoe UI,Ubuntu,Helvetica,Arial,sans-serif">',
        f'<rect x="0.5" y="0.5" rx="6" width="{W - 1}" height="164" fill="#fffefe" stroke="#e4e2e2"/>',
        '<text x="25" y="35" font-size="18" font-weight="600" fill="#2f80ed">Languages</text>',
        f'<text x="375" y="35" font-size="11" fill="#858585" text-anchor="end">{HEADER_ACCOUNTS}</text>',
        f'<clipPath id="c"><rect x="{BX}" y="52" width="{BW}" height="8" rx="4"/></clipPath><g clip-path="url(#c)">',
    ]
    x = BX
    for k, v in top:
        w = BW * v / s
        out.append(
            f'<rect x="{x:.2f}" y="52" width="{w + 0.5:.2f}" height="8" fill="{COLORS.get(k, "#999")}"/>'
        )
        x += w
    out.append("</g>")
    for i, (k, v) in enumerate(top):
        cx = 25 + (i % 2) * 175
        cy = 85 + (i // 2) * 25
        out.append(
            f'<circle cx="{cx + 5}" cy="{cy - 4}" r="5" fill="{COLORS.get(k, "#999")}"/>'
            f'<text x="{cx + 16}" y="{cy}" font-size="12" fill="#434d58">{k} {100 * v / s:.1f}%</text>'
        )
    out.append("</svg>")
    return "\n".join(out)


def main() -> int:
    pandaero_token = os.environ.get("PANDAERO_TOKEN") or None
    celestial_token = os.environ.get("CELESTIAL_FIX_TOKEN") or None
    no_tokens = not pandaero_token and not celestial_token

    all_repos: list[tuple[dict, str | None]] = []
    any_list_ok = False
    any_list_fail = False

    for login, env_key in ACCOUNTS:
        token = os.environ.get(env_key) or None
        repos, ok = list_owned_repos(login, token)
        if ok:
            any_list_ok = True
            for r in repos:
                all_repos.append((r, token))
        else:
            any_list_fail = True

    if no_tokens and any_list_fail and not any_list_ok:
        print("unchanged")
        return 0

    if not all_repos:
        print("unchanged")
        return 0

    tot: collections.Counter[str] = collections.Counter()
    for repo, token in all_repos:
        langs = repo_languages(repo["full_name"], token)
        if not langs:
            continue
        for lang, nbytes in langs.items():
            if lang not in SKIP:
                tot[lang] += nbytes

    if not tot:
        print("unchanged")
        return 0

    top = tot.most_common(6)
    svg = render_svg(top)

    prev: str | None = None
    if os.path.isfile(OUTPUT):
        with open(OUTPUT, encoding="utf-8") as f:
            prev = f.read()

    if prev == svg:
        print("unchanged")
        return 0

    os.makedirs(os.path.dirname(OUTPUT), exist_ok=True)
    with open(OUTPUT, "w", encoding="utf-8") as f:
        f.write(svg)
    print("languages.svg updated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())