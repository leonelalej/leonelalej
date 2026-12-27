#!/usr/bin/env python3
"""
Generate bespoke Midnight-Blue GitHub profile SVGs for Leon (@leonelalej):
  1. assets/sonic-loop.svg  — Animated Sonic Loop-de-Loop over real 52-week contributions
  2. assets/stats-hud.svg   — Live GitHub overview metrics & top languages bar

Works in GitHub Actions (using GITHUB_TOKEN env var) or locally via --input <json>.
Zero external Python dependencies (stdlib only).
"""

from __future__ import annotations

import argparse
import html
import json
import math
import os
import sys
import urllib.request
from pathlib import Path

GRAPHQL_ENDPOINT = "https://api.github.com/graphql"

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      nodes {
        name
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node {
              name
              color
            }
          }
        }
      }
    }
    pullRequests(first: 1) {
      totalCount
    }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
            color
          }
        }
      }
    }
  }
}
""".strip()

# Cohesive electric-blue heatmap tiers (Level 0 .. 4)
BLUE_TIERS = [
    "#0f1a30",  # 0 contributions
    "#1e3a8a",  # low
    "#2563eb",  # medium
    "#3b82f6",  # high
    "#38bdf8",  # super-sonic cyan
]

LANG_FALLBACK_COLORS = {
    "TypeScript": "#3178c6",
    "JavaScript": "#facc15",
    "Astro": "#ff5d01",
    "Python": "#38bdf8",
    "Rust": "#fb923c",
    "C#": "#a855f7",
    "C++": "#60a5fa",
    "Vue": "#34d399",
    "HTML": "#f97316",
    "CSS": "#6366f1",
    "Shell": "#4ade80",
}


def fetch_github_data(username: str, token: str) -> dict:
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        GRAPHQL_ENDPOINT,
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": f"{username}-profile-generator",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GitHub GraphQL errors: {data['errors']}")
    return data


def load_json_auto_encoding(path: Path) -> dict:
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16")
    else:
        text = raw.decode("utf-8-sig")
    return json.loads(text)


def compute_metrics(data: dict) -> dict:
    user = data["data"]["user"]
    repos = user["repositories"]
    cc = user["contributionsCollection"]
    cal = cc["contributionCalendar"]
    weeks = cal["weeks"]

    # Flatten days to compute streaks
    days = [day for w in weeks for day in w["contributionDays"]]
    best_streak = 0
    run = 0
    for d in days:
        if d["contributionCount"] > 0:
            run += 1
            if run > best_streak:
                best_streak = run
        else:
            run = 0

    # Active days count
    active_days = sum(1 for d in days if d["contributionCount"] > 0)
    max_day = max((d["contributionCount"] for d in days), default=1) or 1

    # Aggregate languages across owned non-fork public repos
    lang_bytes: dict[str, int] = {}
    lang_colors: dict[str, str] = {}
    stars = 0
    for node in repos["nodes"]:
        stars += node.get("stargazerCount", 0)
        for edge in node["languages"]["edges"]:
            name = edge["node"]["name"]
            size = edge["size"]
            lang_bytes[name] = lang_bytes.get(name, 0) + size
            if name not in lang_colors:
                lang_colors[name] = edge["node"].get("color") or LANG_FALLBACK_COLORS.get(name, "#3b82f6")

    total_lang_bytes = sum(lang_bytes.values()) or 1
    top_langs = sorted(lang_bytes.items(), key=lambda kv: -kv[1])[:6]
    languages = [
        {
            "name": name,
            "bytes": size,
            "pct": (size / total_lang_bytes) * 100.0,
            "color": LANG_FALLBACK_COLORS.get(name, lang_colors.get(name, "#3b82f6")),
        }
        for name, size in top_langs
    ]

    return {
        "total_contributions": cal["totalContributions"],
        "public_repos": repos["totalCount"],
        "pull_requests": user["pullRequests"]["totalCount"],
        "stars": stars,
        "best_streak": best_streak,
        "active_days": active_days,
        "max_day": max_day,
        "weeks": weeks,
        "languages": languages,
    }


def contribution_level(count: int, max_day: int) -> int:
    if count <= 0:
        return 0
    ratio = count / max(max_day, 4)
    if count == 1 or ratio <= 0.25:
        return 1
    if ratio <= 0.50:
        return 2
    if ratio <= 0.78:
        return 3
    return 4


def build_sonic_loop_svg(username: str, metrics: dict) -> str:
    """Render a calm, continuous racing loop over the real contribution calendar."""
    from datetime import date

    width, height = 840, 284
    weeks = metrics["weeks"][-53:]
    cell, gap = 11.4, 3.3
    step = cell + gap
    grid_w = max(0, len(weeks) * step - gap)
    grid_x = (width - grid_w) / 2
    grid_y = 150
    cells, month_labels = [], []
    last_month = None
    for wi, week in enumerate(weeks):
        days = week["contributionDays"]
        if days:
            month = date.fromisoformat(days[0]["date"]).strftime("%b")
            if month != last_month:
                if wi <= len(weeks) - 3 and (wi != 0 or date.fromisoformat(days[0]["date"]).day <= 14):
                    month_labels.append(f'<text class="muted" x="{grid_x + wi * step:.1f}" y="141">{month}</text>')
                last_month = month
        for day in days:
            day_date = date.fromisoformat(day["date"])
            gx = grid_x + wi * step
            gy = grid_y + ((day_date.weekday() + 1) % 7) * step
            count = day["contributionCount"]
            fill = BLUE_TIERS[contribution_level(count, metrics["max_day"])]
            cells.append(f'<rect x="{gx:.1f}" y="{gy:.1f}" width="{cell}" height="{cell}" rx="2.8" fill="{fill}"><title>{html.escape(day["date"])}: {count}</title></rect>')

    # Closed, continuous figure-eight; motion remains in its own visual zone.
    track = "M 618 73 C 580 30 527 28 507 64 C 484 106 543 127 580 101 C 614 78 663 21 712 37 C 756 51 759 101 724 113 C 683 128 653 111 618 73 Z"
    dash = []
    for phase, radius, color, opacity in ((0.42, 3.0, "#2563eb", 0.27), (0.27, 4.4, "#3b82f6", 0.46), (0.13, 5.8, "#38bdf8", 0.70), (0.0, 7.0, "#e0f2fe", 1.0)):
        dash.append(f'<circle class="motion" cx="0" cy="0" r="{radius}" fill="{color}" opacity="{opacity}"><animateMotion path="{track}" dur="6.8s" begin="-{phase + 1.4:.2f}s" repeatCount="indefinite"/></circle>')
    total = metrics["total_contributions"]
    streak = metrics["best_streak"]
    prs = metrics["pull_requests"]
    user = html.escape(username)
    legend = "".join(f'<rect x="{707 + i * 14}" y="259" width="10" height="10" rx="2.5" fill="{color}"/>' for i, color in enumerate(BLUE_TIERS))
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" fill="none" role="img" aria-labelledby="sonic-title sonic-desc">
  <title id="sonic-title">Blue Hill Zone · Contribution loop (@{user})</title>
  <desc id="sonic-desc">Continuous electric-blue racing loop and real GitHub contribution calendar for @{user}: {total} contributions.</desc>
  <defs>
    <linearGradient id="background" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#071021"/><stop offset="1" stop-color="#0b1934"/></linearGradient>
    <linearGradient id="rail" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#2563eb"/><stop offset=".5" stop-color="#38bdf8"/><stop offset="1" stop-color="#2563eb"/></linearGradient>
    <clipPath id="raceClip"><rect x="460" y="10" width="330" height="115"/></clipPath>
    <radialGradient id="halo"><stop stop-color="#2563eb" stop-opacity=".15"/><stop offset="1" stop-color="#2563eb" stop-opacity="0"/></radialGradient>
  </defs>
  <style>
    .label {{ font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 10px; font-weight: 700; letter-spacing: .08em; fill: #93c5fd; }}
    .headline {{ font-family: system-ui, -apple-system, Segoe UI, sans-serif; font-size: 28px; font-weight: 700; fill: #f1f5f9; }}
    .muted {{ font-family: system-ui, -apple-system, Segoe UI, sans-serif; font-size: 10.5px; fill: #94a3b8; }}
    .value {{ font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 13px; font-weight: 700; fill: #bae6fd; }}
    @media (prefers-reduced-motion: reduce) {{ .motion {{ display: none; }} }}
  </style>
  <rect x=".5" y=".5" width="839" height="283" rx="12" fill="url(#background)" stroke="#1e3a6e"/>
  <text class="label" x="30" y="28">BLUE HILL ZONE / ACTIVITY</text>
  <text class="headline" x="30" y="62">{total:,} contributions</text>
  <text class="muted" x="31" y="83">A year of building, one commit at a time.</text>
  <g transform="translate(30 98)"><rect width="102" height="22" rx="5" fill="#102442" stroke="#1e3a6e"/><text class="value" x="10" y="15">{prs:,} PRs</text></g>
  <g transform="translate(141 98)"><rect width="156" height="22" rx="5" fill="#102442" stroke="#1e3a6e"/><text class="value" x="10" y="15">{streak}d best streak</text></g>
  <ellipse cx="625" cy="76" rx="156" ry="65" fill="url(#halo)"/>
  <path d="{track}" stroke="#112d57" stroke-width="11" stroke-linejoin="round" stroke-linecap="round"/>
  <path d="{track}" stroke="url(#rail)" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>
  <circle cx="618" cy="73" r="5" stroke="#93c5fd" stroke-width="1.4"/>
  <g clip-path="url(#raceClip)">{"".join(dash)}</g>
  <path d="M 30 129 H 810" stroke="#1b3159"/>
  <g>{"".join(month_labels)}</g>
  <g>{"".join(cells)}</g>
  <text class="muted" x="30" y="268">@{user} · Last 52 weeks on GitHub</text>
  <text class="muted" x="674" y="268">Less</text>
  {legend}
  <text class="muted" x="778" y="268">More</text>
</svg>
"""


def build_stats_hud_svg(username: str, metrics: dict) -> str:
    width = 840
    height = 176
    user_esc = html.escape(username)

    stat_cards = [
        ("CONTRIBUTIONS", str(metrics["total_contributions"]), "past year", "#38bdf8"),
        ("PULL REQUESTS", str(metrics["pull_requests"]), "open source & repos", "#60a5fa"),
        ("PUBLIC REPOS", str(metrics["public_repos"]), "active on GitHub", "#3b82f6"),
        ("BEST STREAK", f"{metrics['best_streak']}d", f"{metrics['active_days']} active days", "#fbbf24"),
    ]

    tiles_svg = []
    for i, (label, val, sub, accent) in enumerate(stat_cards):
        col = i % 2
        row = i // 2
        tx = 22 + col * 192
        ty = 48 + row * 56
        tiles_svg.append(
            f"""  <g transform="translate({tx},{ty})">
    <rect width="182" height="48" rx="8" fill="#0b152a" stroke="#1b3159"/>
    <rect x="0" y="10" width="3" height="28" rx="1.5" fill="{accent}"/>
    <text class="k" x="14" y="18">{label}</text>
    <text class="v" x="14" y="38">{html.escape(val)}</text>
    <text class="s" x="170" y="37" text-anchor="end">{html.escape(sub)}</text>
  </g>"""
        )

    # Top Languages Bar & Legend (right panel: x = 428..818)
    bar_x = 434
    bar_y = 54
    bar_w = 382
    langs = metrics["languages"]

    segments_svg = []
    cur_x = float(bar_x)
    for idx, lang in enumerate(langs):
        seg_w = max(4.0, (lang["pct"] / 100.0) * bar_w)
        if idx == len(langs) - 1:
            seg_w = max(2.0, (bar_x + bar_w) - cur_x)
        segments_svg.append(
            f'<rect x="{cur_x:.1f}" y="{bar_y}" width="{seg_w:.1f}" height="12" fill="{lang["color"]}"/>'
        )
        cur_x += seg_w

    legend_svg = []
    for idx, lang in enumerate(langs[:6]):
        col = idx % 2
        row = idx // 2
        lx = 434 + col * 194
        ly = 90 + row * 25
        name = html.escape(lang["name"])
        pct = f"{lang['pct']:.1f}%"
        legend_svg.append(
            f"""  <g transform="translate({lx},{ly})">
    <circle cx="5" cy="-4" r="4.2" fill="{lang['color']}"/>
    <text class="ln" x="16" y="0">{name}</text>
    <text class="lp" x="178" y="0" text-anchor="end">{pct}</text>
  </g>"""
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" fill="none" role="img" aria-labelledby="hud-title">
  <title id="hud-title">GitHub Stats &amp; Languages · Leon (@{user_esc})</title>
  <defs>
    <linearGradient id="hudBg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#060d1f"/>
      <stop offset="100%" stop-color="#0b1730"/>
    </linearGradient>
    <clipPath id="langBarClip">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="12" rx="6"/>
    </clipPath>
  </defs>
  <style>
    .hdr {{ font-family: 'JetBrains Mono', ui-monospace, Menlo, Consolas, monospace; font-size: 11px; font-weight: 700; letter-spacing: 0.08em; fill: #38bdf8 }}
    .k {{ font-family: 'JetBrains Mono', ui-monospace, Menlo, Consolas, monospace; font-size: 9.5px; font-weight: 600; letter-spacing: 0.06em; fill: #7c93b8 }}
    .v {{ font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Helvetica, Arial, sans-serif; font-size: 18px; font-weight: 700; fill: #f1f5f9 }}
    .s {{ font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Helvetica, Arial, sans-serif; font-size: 10.5px; fill: #64748b }}
    .ln {{ font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Helvetica, Arial, sans-serif; font-size: 12.5px; font-weight: 600; fill: #dbe4f0 }}
    .lp {{ font-family: 'JetBrains Mono', ui-monospace, Menlo, Consolas, monospace; font-size: 11.5px; fill: #93c5fd }}
  </style>

  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="12" fill="url(#hudBg)" stroke="#1e3a6e" stroke-width="1.2"/>

  <!-- Section Headers -->
  <text class="hdr" x="24" y="30">GITHUB TELEMETRY</text>
  <text class="hdr" x="434" y="30">TOP LANGUAGES</text>
  <line x1="414" y1="22" x2="414" y2="154" stroke="#1b3159" stroke-width="1"/>

  <!-- Left 2x2 Metric Tiles -->
{chr(10).join(tiles_svg)}

  <!-- Right Language Bar -->
  <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="12" rx="6" fill="#10203e"/>
  <g clip-path="url(#langBarClip)">
    {"".join(segments_svg)}
  </g>

  <!-- Right Language Legend -->
{chr(10).join(legend_svg)}
</svg>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Sonic Loop and Stats HUD SVGs.")
    parser.add_argument("--username", default="leonelalej")
    parser.add_argument("--input", type=Path, help="Optional local GraphQL JSON file instead of live API call.")
    parser.add_argument("--out-dir", type=Path, default=Path("assets"))
    args = parser.parse_args()

    if args.input:
        data = load_json_auto_encoding(args.input)
    else:
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        if not token:
            print("Error: GITHUB_TOKEN environment variable is required.", file=sys.stderr)
            return 1
        data = fetch_github_data(args.username, token)

    metrics = compute_metrics(data)
    args.out_dir.mkdir(parents=True, exist_ok=True)

    sonic_svg = build_sonic_loop_svg(args.username, metrics)
    stats_svg = build_stats_hud_svg(args.username, metrics)

    (args.out_dir / "sonic-loop.svg").write_text(sonic_svg, encoding="utf-8")
    (args.out_dir / "stats-hud.svg").write_text(stats_svg, encoding="utf-8")

    print(
        f"Generated sonic-loop.svg & stats-hud.svg for @{args.username} "
        f"({metrics['total_contributions']} contributions, {metrics['pull_requests']} PRs, "
        f"{metrics['public_repos']} public repos, best streak {metrics['best_streak']}d)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
