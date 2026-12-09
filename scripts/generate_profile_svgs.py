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
    width = 840
    height = 316

    # Loop-de-Loop geometry
    cx, cy, r = 472.0, 108.0, 50.0
    ground_y = cy + r  # 158.0
    start_x = -26.0
    end_x = 866.0

    entry_len = cx - start_x           # 498.0
    loop_len = 2.0 * math.pi * r       # 314.159
    exit_len = end_x - cx              # 394.0
    total_len = entry_len + loop_len + exit_len
    lap_dur = 4.6  # seconds
    # Start mid-loop at t=0 so Sonic is immediately blazing through the Loop-de-Loop on load!
    phase = 2.38

    # Smooth C1-continuous Sonic loop path (counterclockwise from 6 o'clock)
    sonic_path = (
        f"M {start_x:.1f} {ground_y:.1f} "
        f"L {cx:.1f} {ground_y:.1f} "
        f"A {r:.1f} {r:.1f} 0 1 0 {cx:.1f} {cy - r:.1f} "
        f"A {r:.1f} {r:.1f} 0 1 0 {cx:.1f} {ground_y:.1f} "
        f"L {end_x:.1f} {ground_y:.1f}"
    )

    # Golden Rings placed along the straightaway + inside the Loop-de-Loop!
    # Each entry: (x, y, distance_along_path)
    rings: list[tuple[float, float, float]] = []
    # Entry straightaway rings (hovering slightly above ground)
    for rx in (110.0, 178.0, 246.0):
        rings.append((rx, ground_y - 12.0, rx - start_x))

    # Loop rings (arcing around the loop at radius r - 6 so Sonic cuts right through!)
    # Angles in degrees measured counterclockwise from 6 o'clock (bottom = 0 deg, right = 90, top = 180, left = 270)
    for deg in (72.0, 118.0, 165.0, 212.0, 258.0):
        rad = math.radians(deg)
        # In screen coords (+y down): 0 deg = (cx, cy+r), 90 deg = (cx+r, cy), 180 deg = (cx, cy-r), 270 deg = (cx-r, cy)
        ring_r = r - 5.0
        rx = cx + ring_r * math.sin(rad)
        ry = cy + ring_r * math.cos(rad)
        s = entry_len + (deg / 360.0) * loop_len
        rings.append((rx, ry, s))

    # Exit straightaway rings
    for rx in (615.0, 685.0, 755.0):
        rings.append((rx, ground_y - 12.0, entry_len + loop_len + (rx - cx)))

    ring_elements = []
    for idx, (rx, ry, dist) in enumerate(rings):
        f = dist / total_len
        f_pre = max(0.0, f - 0.012)
        f_hit = min(0.985, f)
        f_post = min(0.992, f + 0.022)
        f_reset = 0.996

        # Ring disappears on collection & respawns next lap
        ring_elements.append(
            f"""    <g transform="translate({rx:.1f},{ry:.1f})">
      <g>
        <ellipse cx="0" cy="0" rx="6.2" ry="7.4" fill="none" stroke="#d97706" stroke-width="3.0"/>
        <ellipse cx="0" cy="0" rx="6.2" ry="7.4" fill="none" stroke="#facc15" stroke-width="1.6"/>
        <ellipse cx="-1.5" cy="-2.2" rx="1.2" ry="1.8" fill="#fef9c3" opacity="0.85"/>
        <animate attributeName="opacity" dur="{lap_dur}s" begin="-{phase:.2f}s" repeatCount="indefinite"
          keyTimes="0;{f_pre:.4f};{f_hit:.4f};{f_reset:.4f};1"
          values="1;1;0;0;1"/>
      </g>
      <circle cx="0" cy="0" r="3" fill="none" stroke="#fef08a" stroke-width="1.8" opacity="0">
        <animate attributeName="opacity" dur="{lap_dur}s" begin="-{phase:.2f}s" repeatCount="indefinite"
          keyTimes="0;{f_pre:.4f};{f_hit:.4f};{f_post:.4f};1"
          values="0;0;0.95;0;0"/>
        <animate attributeName="r" dur="{lap_dur}s" begin="-{phase:.2f}s" repeatCount="indefinite"
          keyTimes="0;{f_pre:.4f};{f_hit:.4f};{f_post:.4f};1"
          values="4;4;6;17;4"/>
      </circle>
    </g>"""
        )

    # Checkered ground tiles along y = 162..176 (Blue Hill Zone homage!)
    checker_rects = []
    tile = 10
    for col in range(0, width // tile):
        x = col * tile
        for row in range(2):
            y = 162 + row * 7
            fill = "#132959" if (col + row) % 2 == 0 else "#0b1836"
            checker_rects.append(f'<rect x="{x}" y="{y}" width="{tile}" height="7" fill="{fill}"/>')

    # Twinkling stars in upper sky
    stars_coords = [
        (42, 56, 1.3, 0.0), (118, 72, 1.0, 0.7), (186, 52, 1.5, 1.3),
        (264, 68, 1.1, 2.0), (336, 50, 1.4, 0.4), (392, 66, 1.0, 1.8),
        (562, 54, 1.5, 0.9), (624, 70, 1.1, 2.4), (696, 52, 1.3, 1.1),
        (768, 64, 1.4, 0.3), (808, 48, 1.0, 1.9), (74, 92, 1.0, 2.2),
        (660, 92, 1.2, 1.5), (792, 94, 1.1, 0.6),
    ]
    star_elements = [
        f'<circle cx="{sx}" cy="{sy}" r="{sr}" fill="#93c5fd" opacity="0.4">'
        f'<animate attributeName="opacity" values="0.2;0.9;0.2" dur="{2.4 + (i % 3) * 0.7:.1f}s" begin="{delay}s" repeatCount="indefinite"/>'
        f"</circle>"
        for i, (sx, sy, sr, delay) in enumerate(stars_coords)
    ]

    # Contribution Grid (52-53 weeks x 7 days)
    weeks = metrics["weeks"][-53:]
    num_weeks = len(weeks)
    cell = 11.4
    gap = 3.3
    step = cell + gap
    grid_w = num_weeks * step - gap
    grid_x0 = (width - grid_w) / 2.0
    grid_y0 = 188.0

    grid_cells = []
    for wi, week in enumerate(weeks):
        gx = grid_x0 + wi * step
        for di, day in enumerate(week["contributionDays"]):
            gy = grid_y0 + di * step
            count = day["contributionCount"]
            lvl = contribution_level(count, metrics["max_day"])
            fill = BLUE_TIERS[lvl]
            stroke = "#182848" if lvl == 0 else "none"
            extra = ' stroke-width="0.7"' if lvl == 0 else ""
            date_str = html.escape(day["date"])
            grid_cells.append(
                f'<rect x="{gx:.1f}" y="{gy:.1f}" width="{cell:.1f}" height="{cell:.1f}" rx="2.4" '
                f'fill="{fill}" stroke="{stroke}"{extra}><title>{date_str}: {count}</title></rect>'
            )

    # Trailing electric-blue Spin-Dash afterimages along sonic_path (inline path= for 100% <img> SMIL support)
    trails = [
        (0.24, 6.0, "#1e40af", 0.28),
        (0.18, 8.0, "#1d4ed8", 0.44),
        (0.12, 10.2, "#2563eb", 0.62),
        (0.06, 12.2, "#38bdf8", 0.80),
    ]
    trail_elements = []
    for delay, rad_orb, col, opa in trails:
        begin = f"-{phase - delay:.2f}s"
        trail_elements.append(
            f"""    <circle r="{rad_orb}" fill="{col}" opacity="{opa}" filter="url(#blueGlow)">
      <animateMotion path="{sonic_path}" dur="{lap_dur}s" begin="{begin}" repeatCount="indefinite" calcMode="linear"/>
    </circle>"""
        )

    # Legend squares
    legend_x = width - 134
    legend_squares = "".join(
        f'<rect x="{legend_x + i * 14}" y="294.5" width="10" height="10" rx="2" fill="{col}"/>'
        for i, col in enumerate(BLUE_TIERS)
    )

    total_c = metrics["total_contributions"]
    prs = metrics["pull_requests"]
    streak = metrics["best_streak"]
    user_esc = html.escape(username)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" fill="none" role="img" aria-labelledby="sonic-title sonic-desc">
  <title id="sonic-title">Blue Hill Zone · Sonic Loop Contribution Graph (@{user_esc})</title>
  <desc id="sonic-desc">Animated electric-blue Sonic spin-dash racing through a Loop-de-Loop collecting golden rings above {user_esc}'s 52-week GitHub contribution graph ({total_c} contributions).</desc>

  <defs>
    <linearGradient id="skyGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#050b18"/>
      <stop offset="55%" stop-color="#0b1a38"/>
      <stop offset="100%" stop-color="#081226"/>
    </linearGradient>
    <radialGradient id="loopAura" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#38bdf8" stop-opacity="0.24"/>
      <stop offset="55%" stop-color="#2563eb" stop-opacity="0.09"/>
      <stop offset="100%" stop-color="#060d1f" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="trackGrad" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#1d4ed8"/>
      <stop offset="50%" stop-color="#38bdf8"/>
      <stop offset="100%" stop-color="#1d4ed8"/>
    </linearGradient>
    <linearGradient id="sweepBeam" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#38bdf8" stop-opacity="0"/>
      <stop offset="50%" stop-color="#38bdf8" stop-opacity="0.16"/>
      <stop offset="100%" stop-color="#38bdf8" stop-opacity="0"/>
    </linearGradient>
    <filter id="blueGlow" x="-40%" y="-40%" width="180%" height="180%">
      <feGaussianBlur stdDeviation="3.2" result="blur"/>
      <feMerge>
        <feMergeNode in="blur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
    <clipPath id="cardClip">
      <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="12"/>
    </clipPath>
    <clipPath id="gridClip">
      <rect x="{grid_x0:.1f}" y="{grid_y0:.1f}" width="{grid_w:.1f}" height="100"/>
    </clipPath>
  </defs>

  <style>
    .hud {{ font-family: 'JetBrains Mono', ui-monospace, 'SF Mono', Menlo, Consolas, monospace; font-size: 11px; font-weight: 700; letter-spacing: 0.06em }}
    .sub {{ font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Helvetica, Arial, sans-serif; font-size: 11px; fill: #64748b }}
  </style>

  <!-- Main Clipped Card -->
  <g clip-path="url(#cardClip)">
    <rect width="{width}" height="{height}" fill="url(#skyGrad)"/>

    <!-- Starlight Sky -->
    {"".join(star_elements)}

    <!-- Distant Blue Hill Mountains -->
    <path d="M 0 162 L 68 118 L 136 146 L 218 106 L 310 150 L 385 122 L 472 156 L 560 112 L 642 144 L 732 104 L 840 148 L 840 162 Z" fill="#0c1b3b"/>
    <path d="M 0 162 L 105 132 L 195 154 L 290 124 L 372 156 L 520 128 L 615 152 L 710 122 L 840 156 L 840 162 Z" fill="#10234d" opacity="0.85"/>

    <!-- Radial Aura behind Loop-de-Loop -->
    <circle cx="{cx:.1f}" cy="{cy:.1f}" r="96" fill="url(#loopAura)"/>

    <!-- Top HUD Bar -->
    <rect x="0" y="0" width="{width}" height="34" fill="#060c1a" fill-opacity="0.72"/>
    <line x1="0" y1="34" x2="{width}" y2="34" stroke="#1b3159" stroke-width="1"/>

    <!-- Zone Name -->
    <polygon points="22,12 28,17 22,22 16,17" fill="#38bdf8"/>
    <text class="hud" x="36" y="21" fill="#e2e8f0">BLUE HILL ZONE</text>
    <text class="hud" x="148" y="21" fill="#3b82f6">·</text>
    <text class="hud" x="160" y="21" fill="#fbbf24">ACT 1</text>

    <!-- Live Counters -->
    <g transform="translate(556, 17)">
      <circle cx="0" cy="0" r="5" fill="none" stroke="#fbbf24" stroke-width="2"/>
      <text class="hud" x="11" y="4" fill="#fde047">{total_c} RINGS</text>
      <text class="hud" x="92" y="4" fill="#334155">|</text>
      <text class="hud" x="106" y="4" fill="#93c5fd">{prs} PRs</text>
      <text class="hud" x="158" y="4" fill="#334155">|</text>
      <text class="hud" x="172" y="4" fill="#38bdf8">STREAK {streak}d</text>
    </g>

    <!-- Blue Hill Checkered Ground Strip -->
    {"".join(checker_rects)}
    <line x1="0" y1="176" x2="{width}" y2="176" stroke="#1b3159" stroke-width="1"/>

    <!-- Sonic Loop-de-Loop Structure -->
    <!-- Outer Dark Track Band -->
    <circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="none" stroke="#0d2252" stroke-width="18"/>
    <!-- Checkered Speed Pattern on Loop -->
    <circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="none" stroke="#1d4ed8" stroke-width="12" stroke-dasharray="10 10"/>
    <!-- Glowing Outer & Inner Rails -->
    <circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r + 9:.1f}" fill="none" stroke="#3b82f6" stroke-width="2" opacity="0.9"/>
    <circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r - 9:.1f}" fill="none" stroke="#38bdf8" stroke-width="1.6" opacity="0.8"/>

    <!-- Horizontal Speed Track Rail -->
    <line x1="0" y1="{ground_y + 4:.1f}" x2="{width}" y2="{ground_y + 4:.1f}" stroke="#1d4ed8" stroke-width="4"/>
    <line x1="0" y1="{ground_y + 1:.1f}" x2="{width}" y2="{ground_y + 1:.1f}" stroke="url(#trackGrad)" stroke-width="2"/>

    <!-- Dash Panel Boost Chevrons before Loop -->
    <g transform="translate(332, 152)">
      <rect x="-4" y="3" width="38" height="6" rx="2" fill="#0f172a" stroke="#38bdf8" stroke-width="1"/>
      <path d="M 2 4 L 7 6 L 2 8 M 11 4 L 16 6 L 11 8 M 20 4 L 25 6 L 20 8" stroke="#fbbf24" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
        <animate attributeName="opacity" values="0.45;1;0.45" dur="0.6s" repeatCount="indefinite"/>
      </path>
    </g>

    <!-- Collectible Golden Rings -->
{chr(10).join(ring_elements)}

    <!-- Sonic Spin-Dash Motion Blur Trails -->
{chr(10).join(trail_elements)}

    <!-- Lead Animated Sonic Spin-Dash Sprite -->
    <g filter="url(#blueGlow)">
      <animateMotion path="{sonic_path}" dur="{lap_dur}s" begin="-{phase:.2f}s" repeatCount="indefinite" calcMode="linear" rotate="auto"/>
      <!-- Spinning Sonic Blue Quills -->
      <g>
        <animateTransform attributeName="transform" type="rotate" from="0" to="360" dur="0.18s" repeatCount="indefinite"/>
        <path d="M 0 -17 L 5 -10 L 13 -13 L 9 -5 L 17 0 L 9 5 L 13 13 L 5 10 L 0 17 L -5 10 L -13 13 L -9 5 L -17 0 L -9 -5 L -13 -13 L -5 -10 Z" fill="#1d4ed8" stroke="#60a5fa" stroke-width="1.2"/>
        <circle cx="0" cy="0" r="11" fill="#2563eb"/>
        <path d="M -7 -5 A 8.5 8.5 0 0 1 7 -5" fill="none" stroke="#e0f2fe" stroke-width="2.3" stroke-linecap="round"/>
        <path d="M 7 5 A 8.5 8.5 0 0 1 -7 5" fill="none" stroke="#38bdf8" stroke-width="2.1" stroke-linecap="round"/>
        <circle cx="0" cy="0" r="4.8" fill="#e0f2fe"/>
      </g>
    </g>

    <!-- Real 52-Week GitHub Contribution Grid -->
    <g>
      {"".join(grid_cells)}
    </g>

    <!-- Synchronized Speed-Sweep Light over Grid -->
    <g clip-path="url(#gridClip)">
      <rect x="-120" y="{grid_y0:.1f}" width="120" height="102" fill="url(#sweepBeam)">
        <animate attributeName="x" from="-120" to="{width + 60}" dur="{lap_dur}s" begin="-{phase:.2f}s" repeatCount="indefinite"/>
      </rect>
    </g>

    <!-- Grid Footer & Legend -->
    <text class="sub" x="{grid_x0:.1f}" y="303">@{user_esc} · Últimas 52 semanas en GitHub</text>
    <text class="sub" x="{legend_x - 36}" y="303">Menos</text>
    {legend_squares}
    <text class="sub" x="{legend_x + 76}" y="303">Más</text>
  </g>

  <!-- Crisp Outer Border -->
  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="12" stroke="#1e3a6e" stroke-width="1.2"/>
</svg>
"""


def build_stats_hud_svg(username: str, metrics: dict) -> str:
    width = 840
    height = 176
    user_esc = html.escape(username)

    stat_cards = [
        ("CONTRIBUCIONES", str(metrics["total_contributions"]), "último año", "#38bdf8"),
        ("PULL REQUESTS", str(metrics["pull_requests"]), "open source & repos", "#60a5fa"),
        ("REPOS PÚBLICOS", str(metrics["public_repos"]), "activos en GitHub", "#3b82f6"),
        ("MEJOR RACHA", f"{metrics['best_streak']}d", f"{metrics['active_days']} días activos", "#fbbf24"),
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
