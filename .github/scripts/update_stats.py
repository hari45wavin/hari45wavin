#!/usr/bin/env python3
"""Generate Newsprint & Brass light/dark SVG stats cards for hari45wavin."""

import json
import os
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

USERNAME = os.environ.get("GH_USERNAME", "hari45wavin")
TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
OUT_DIR = Path(__file__).resolve().parents[2] / "assets"

QUERY = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    contributionsCollection {
      contributionCalendar { totalContributions }
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
    }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      nodes {
        name
        stargazerCount
        forkCount
        languages(first: 8, orderBy: { field: SIZE, direction: DESC }) {
          edges {
            size
            node { name }
          }
        }
      }
    }
    pullRequests { totalCount }
  }
}
"""

THEMES = {
    "light": {
        "bg": "#e8e8e3",
        "surface": "#dcdcd6",
        "ink": "#181715",
        "muted": "#585751",
        "accent": "#bfb21a",
        "border": "#cfcfc7",
        "langs": ["#181715", "#bfb21a", "#585751", "#8c8332", "#a5a399", "#cfcfc7"],
    },
    "dark": {
        "bg": "#181715",
        "surface": "#23221f",
        "ink": "#e8e8e3",
        "muted": "#b0afa8",
        "accent": "#bfb21a",
        "border": "#2f2d29",
        "langs": ["#e8e8e3", "#bfb21a", "#9c9a91", "#847c18", "#5f5d55", "#3a3832"],
    },
}


def fetch_stats():
    if not TOKEN:
        raise RuntimeError("GITHUB_TOKEN / GH_TOKEN is required to query GitHub GraphQL API.")
    payload = json.dumps({"query": QUERY, "variables": {"login": USERNAME}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": f"{USERNAME}-profile-stats",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GraphQL errors: {data['errors']}")
    user = data["data"]["user"]
    repos = user["repositories"]["nodes"]
    lang_bytes = {}
    stars = 0
    project_count = 0
    for repo in repos:
        stars += repo.get("stargazerCount", 0)
        if repo.get("name", "").lower() == USERNAME.lower():
            continue
        project_count += 1
        for edge in repo.get("languages", {}).get("edges", []):
            name = edge["node"]["name"]
            if name in {"CSS", "SCSS", "Batchfile", "Shell", "Dockerfile"}:
                continue
            lang_bytes[name] = lang_bytes.get(name, 0) + edge["size"]

    total_bytes = sum(lang_bytes.values()) or 1
    top_langs = sorted(lang_bytes.items(), key=lambda x: x[1], reverse=True)[:5]
    others_bytes = total_bytes - sum(v for _, v in top_langs)
    langs = [(name, round(val / total_bytes * 100, 1)) for name, val in top_langs]
    if others_bytes / total_bytes >= 0.015:
        langs.append(("Other", round(others_bytes / total_bytes * 100, 1)))
    else:
        shown_total = sum(val for _, val in top_langs) or 1
        langs = [(name, round(val / shown_total * 100, 1)) for name, val in top_langs]

    # Normalize rounding drift onto the largest slice so ordering stays truthful
    s = sum(p for _, p in langs)
    if s > 0 and langs:
        langs[0] = (langs[0][0], round(langs[0][1] + (100.0 - s), 1))

    cc = user["contributionsCollection"]
    return {
        "contributions": cc["contributionCalendar"]["totalContributions"],
        "pull_requests": user["pullRequests"]["totalCount"],
        "stars": stars,
        "repos": project_count,
        "langs": langs,
    }


def esc(text: str) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def render_svg(stats: dict, theme_name: str, updated: str) -> str:
    t = THEMES[theme_name]
    metrics = [
        ("CONTRIBUTIONS", f"{stats['contributions']:,}", "last 12 months"),
        ("PULL REQUESTS", f"{stats['pull_requests']:,}", "authored on GitHub"),
        ("STARS EARNED", f"{stats['stars']:,}", "original public repos"),
        ("ORIGINAL REPOS", f"{stats['repos']:,}", "shipped & maintained"),
    ]

    cols = []
    col_w = 205
    start_x = 40
    for i, (label, value, sub) in enumerate(metrics):
        x = start_x + i * col_w
        sep = (
            f'<line x1="{x - 16}" y1="36" x2="{x - 16}" y2="104" stroke="{t["border"]}" stroke-width="1"/>'
            if i > 0
            else ""
        )
        accent_dot = f'<rect x="{x}" y="38" width="6" height="6" fill="{t["accent"]}"/>' if i == 0 else ""
        label_x = x + 12 if i == 0 else x
        cols.append(
            f"""{sep}
  {accent_dot}
  <text x="{label_x}" y="45" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10" letter-spacing="1.4" fill="{t['muted']}">{esc(label)}</text>
  <text x="{x}" y="86" font-family="Georgia, 'Times New Roman', serif" font-size="38" font-weight="700" letter-spacing="-0.6" fill="{t['ink']}">{esc(value)}</text>
  <text x="{x}" y="105" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="11" fill="{t['muted']}">{esc(sub)}</text>"""
        )

    bar_x = 40
    bar_y = 136
    bar_w = 820
    bar_h = 10
    bar_rects = []
    legend_items = []
    cursor_x = bar_x
    legend_x = 40
    for idx, (name, pct) in enumerate(stats["langs"]):
        w = round(bar_w * (pct / 100.0), 2)
        if idx == len(stats["langs"]) - 1:
            w = max(0.0, round(bar_x + bar_w - cursor_x, 2))
        color = t["langs"][idx % len(t["langs"])]
        bar_rects.append(f'<rect x="{cursor_x:.2f}" y="{bar_y}" width="{w:.2f}" height="{bar_h}" fill="{color}"/>')
        cursor_x += w

        legend_items.append(
            f'<rect x="{legend_x}" y="160" width="8" height="8" rx="1" fill="{color}"/>'
            f'<text x="{legend_x + 13}" y="168" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10.5" fill="{t["ink"]}">{esc(name)}</text>'
            f'<text x="{legend_x + 13 + len(name) * 6.8 + 5:.1f}" y="168" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10" fill="{t["muted"]}">{pct:.1f}%</text>'
        )
        legend_x += max(108, int(len(name) * 6.8 + 64))

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="900" height="186" viewBox="0 0 900 186" role="img" aria-label="GitHub snapshot for {esc(USERNAME)}">
  <title>GitHub snapshot for {esc(USERNAME)}</title>
  <rect x="0.5" y="0.5" width="899" height="185" rx="2" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1"/>
  <rect x="0" y="0" width="900" height="3" fill="{t['accent']}"/>
  <text x="40" y="24" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="9.5" letter-spacing="1.8" fill="{t['muted']}">PUBLIC SNAPSHOT  ·  @{esc(USERNAME.upper())}</text>
  <text x="860" y="24" text-anchor="end" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="9.5" letter-spacing="1.2" fill="{t['muted']}">UPDATED {esc(updated)}</text>
  {"".join(cols)}
  <line x1="40" y1="122" x2="860" y2="122" stroke="{t['border']}" stroke-width="1"/>
  <g>{"".join(bar_rects)}</g>
  <g>{"".join(legend_items)}</g>
</svg>
"""


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if "--static" in sys.argv:
        # Optional offline bootstrap JSON via env STATS_JSON
        stats = json.loads(os.environ["STATS_JSON"])
    else:
        stats = fetch_stats()

    updated = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    for theme in ("light", "dark"):
        out_path = OUT_DIR / f"stats-{theme}.svg"
        out_path.write_text(render_svg(stats, theme, updated), encoding="utf-8")
        print(f"Wrote {out_path}")


if __name__ == "__main__":
    main()
