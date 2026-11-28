#!/usr/bin/env python3
"""Generate Tokyo Synthwave HUD SVGs from live GitHub GraphQL telemetry."""

import argparse
import datetime
import html
import json
import os
import pathlib
import sys
import urllib.error
import urllib.request

GRAPHQL_URL = "https://api.github.com/graphql"

QUERY = """
query($login: String!) {
  user(login: $login) {
    followers {
      totalCount
    }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, orderBy: {field: UPDATED_AT, direction: DESC}) {
      totalCount
      nodes {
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
  }
}
"""

THEMES = {
    "dark": {
        "bg": "#09071A",
        "panel": "#120D2B",
        "track": "#1E1645",
        "border": "#4C1D95",
        "cyan": "#00E5FF",
        "pink": "#FF2E97",
        "green": "#00FF9F",
        "purple": "#A855F7",
        "amber": "#FFB800",
        "text": "#F8FAFC",
        "muted": "#A5B4FC",
        "wave_top": "#00E5FF",
        "wave_bot": "#FF2E97",
    },
    "light": {
        "bg": "#FAF7FF",
        "panel": "#FFFFFF",
        "track": "#EDE9FE",
        "border": "#DDD6FE",
        "cyan": "#0284C7",
        "pink": "#DB2777",
        "green": "#059669",
        "purple": "#7C3AED",
        "amber": "#D97706",
        "text": "#1E1B4B",
        "muted": "#5B527A",
        "wave_top": "#0284C7",
        "wave_bot": "#7C3AED",
    },
}


def fetch_github_stats(login: str, token: str) -> dict:
    """Fetch user contributions and owned repository language totals via GraphQL."""
    payload = json.dumps({"query": QUERY, "variables": {"login": login}}).encode("utf-8")
    req = urllib.request.Request(
        GRAPHQL_URL,
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "insiderhack-synthwave-telemetry",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GraphQL error: {data['errors']}")
    user = data.get("data", {}).get("user")
    if not user:
        raise RuntimeError(f"GitHub user not found: {login}")
    return user


def compute_metrics(user: dict) -> dict:
    """Compute weekly commits, streaks, 31-day waveform, and top languages."""
    cc = user["contributionsCollection"]
    cal = cc["contributionCalendar"]

    days = []
    for week in cal["weeks"]:
        for day in week["contributionDays"]:
            days.append((day["date"], int(day["contributionCount"])))
    days.sort(key=lambda x: x[0])

    last7 = days[-7:] if len(days) >= 7 else days
    last30 = days[-30:] if len(days) >= 30 else days
    last31 = days[-31:] if len(days) >= 31 else days

    weekly_total = sum(c for _, c in last7)
    monthly_total = sum(c for _, c in last30)
    yearly_total = int(cal["totalContributions"])

    idx = len(days) - 1
    if idx >= 0 and days[idx][1] == 0:
        idx -= 1
    current_streak = 0
    while idx >= 0 and days[idx][1] > 0:
        current_streak += 1
        idx -= 1

    longest_streak = 0
    run = 0
    active_days = 0
    for _, count in days:
        if count > 0:
            active_days += 1
            run += 1
            if run > longest_streak:
                longest_streak = run
        else:
            run = 0

    active_pct = round((active_days / max(1, len(days))) * 100)

    lang_bytes: dict[str, int] = {}
    lang_colors: dict[str, str] = {}
    for repo in user["repositories"]["nodes"]:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            size = int(edge["size"])
            color = edge["node"].get("color") or "#00E5FF"
            lang_bytes[name] = lang_bytes.get(name, 0) + size
            lang_colors.setdefault(name, color)

    total_bytes = sum(lang_bytes.values())
    sorted_langs = sorted(lang_bytes.items(), key=lambda kv: kv[1], reverse=True)[:5]
    top_langs = []
    for name, size in sorted_langs:
        pct = (size / total_bytes) * 100 if total_bytes > 0 else 0.0
        top_langs.append({"name": name, "pct": pct, "color": lang_colors[name]})

    return {
        "last7": last7,
        "last31": last31,
        "weekly_total": weekly_total,
        "monthly_total": monthly_total,
        "yearly_total": yearly_total,
        "current_streak": current_streak,
        "longest_streak": longest_streak,
        "active_pct": active_pct,
        "repo_count": int(user["repositories"]["totalCount"]),
        "pr_count": int(cc["totalPullRequestContributions"]),
        "followers": int(user["followers"]["totalCount"]),
        "top_langs": top_langs,
        "synced_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }


def render_telemetry_svg(m: dict, mode: str) -> str:
    """Render the 3-panel Tokyo Synthwave Telemetry HUD SVG with subtle motion."""
    t = THEMES[mode]
    last7 = m["last7"]
    max_7 = max([c for _, c in last7] + [1])

    bars_svg = []
    for i, (date_str, count) in enumerate(last7):
        bx = 42 + i * 36
        bar_h = max(4, round((count / max_7) * 56)) if count > 0 else 3
        by = 180 - bar_h
        is_peak = count == max_7 and count > 0
        col = t["pink"] if is_peak else (t["cyan"] if count > 0 else t["track"])
        weekday = datetime.date.fromisoformat(date_str).strftime("%a")[0]
        count_txt = str(count) if count > 0 else ""
        pulse_anim = (
            '<animate attributeName="opacity" values="0.72;1;0.72" dur="3.6s" repeatCount="indefinite"/>'
            if is_peak
            else ""
        )
        bars_svg.append(
            f'<rect x="{bx}" y="124" width="22" height="56" rx="3" fill="{t["track"]}"/>'
            f'<rect x="{bx}" y="{by}" width="22" height="{bar_h}" rx="3" fill="{col}">{pulse_anim}</rect>'
            + (
                f'<text x="{bx + 11}" y="{by - 4}" text-anchor="middle" font-family="\'SFMono-Regular\', Consolas, Menlo, monospace" font-size="9" fill="{col}">{html.escape(count_txt)}</text>'
                if count_txt
                else ""
            )
            + f'<text x="{bx + 11}" y="196" text-anchor="middle" font-family="\'SFMono-Regular\', Consolas, Menlo, monospace" font-size="10" fill="{t["muted"]}">{html.escape(weekday)}</text>'
        )

    circ = 238.76
    ratio = min(1.0, m["current_streak"] / max(7, m["longest_streak"], 1))
    dash = round(max(12.0 if m["current_streak"] > 0 else 0.0, ratio * circ), 1)

    lang_rows = []
    top_bar_w = 0
    if m["top_langs"]:
        for idx, lang in enumerate(m["top_langs"]):
            y = 84 + idx * 24
            bar_w = max(8, round((lang["pct"] / 100.0) * 256))
            if idx == 0:
                top_bar_w = bar_w
            safe_name = html.escape(lang["name"][:18])
            safe_color = html.escape(lang["color"])
            lang_rows.append(
                f'<text x="664" y="{y}" font-family="\'SFMono-Regular\', Consolas, Menlo, monospace" font-size="11" fill="{t["text"]}">{safe_name}</text>'
                f'<text x="920" y="{y}" text-anchor="end" font-family="\'SFMono-Regular\', Consolas, Menlo, monospace" font-size="11" fill="{safe_color}">{lang["pct"]:.1f}%</text>'
                f'<rect x="664" y="{y + 5}" width="256" height="5" rx="2.5" fill="{t["track"]}"/>'
                f'<rect x="664" y="{y + 5}" width="{bar_w}" height="5" rx="2.5" fill="{safe_color}"/>'
            )
    else:
        lang_rows.append(
            f'<text x="664" y="100" font-family="\'SFMono-Regular\', Consolas, Menlo, monospace" font-size="11" fill="{t["muted"]}">No language bytes detected yet</text>'
        )

    sheen_svg = ""
    if top_bar_w > 24:
        end_x = 664 + top_bar_w - 18
        sheen_svg = (
            f'<rect x="664" y="89" width="18" height="5" rx="2.5" fill="#FFFFFF" opacity="0">'
            f'<animate attributeName="x" values="664;{end_x};664" dur="7.6s" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values="0;0.45;0" dur="7.6s" repeatCount="indefinite"/></rect>'
        )

    return f"""<svg width="960" height="245" viewBox="0 0 960 245" xmlns="http://www.w3.org/2000/svg">
  <path d="M12,1 L948,1 L959,12 L959,233 L948,244 L12,244 L1,233 L1,12 Z" fill="{t["bg"]}" stroke="{t["border"]}" stroke-width="1.2"/>
  <text x="20" y="24" font-family="'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace" font-size="10.5" font-weight="700" fill="{t["cyan"]}">LIVE GITHUB TELEMETRY // GRAPHQL AUTO-SYNC</text>
  <text x="940" y="24" text-anchor="end" font-family="'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace" font-size="10" fill="{t["muted"]}">SYNCED {html.escape(m["synced_at"])}</text>

  <!-- Panel 1: Commits This Week -->
  <rect x="18" y="38" width="296" height="190" rx="8" fill="{t["panel"]}" stroke="{t["cyan"]}" stroke-opacity="0.45" stroke-width="1"/>
  <text x="36" y="58" font-family="'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace" font-size="11" font-weight="700" fill="{t["cyan"]}">01 // COMMITS THIS WEEK</text>
  <text x="36" y="92" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="28" font-weight="800" fill="{t["text"]}">{m["weekly_total"]} <tspan font-size="12.5" font-weight="500" fill="{t["muted"]}">contribs (7d)</tspan></text>
  {"".join(bars_svg)}
  <text x="36" y="218" font-family="'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace" font-size="10.5" fill="{t["muted"]}">30d: <tspan fill="{t["amber"]}">{m["monthly_total"]}</tspan>   ·   Year: <tspan fill="{t["cyan"]}">{m["yearly_total"]}</tspan></text>

  <!-- Panel 2: Commit Streak -->
  <rect x="332" y="38" width="296" height="190" rx="8" fill="{t["panel"]}" stroke="{t["pink"]}" stroke-opacity="0.45" stroke-width="1"/>
  <text x="350" y="58" font-family="'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace" font-size="11" font-weight="700" fill="{t["pink"]}">02 // COMMIT STREAK</text>
  <circle cx="480" cy="118" r="38" fill="none" stroke="{t["pink"]}" stroke-width="1" opacity="0">
    <animate attributeName="r" values="38;48" dur="5.2s" repeatCount="indefinite"/>
    <animate attributeName="opacity" values="0.55;0" dur="5.2s" repeatCount="indefinite"/>
  </circle>
  <circle cx="480" cy="118" r="38" fill="none" stroke="{t["track"]}" stroke-width="7"/>
  <circle cx="480" cy="118" r="38" fill="none" stroke="{t["pink"]}" stroke-width="7" stroke-dasharray="{dash} {circ}" stroke-linecap="round" transform="rotate(-90 480 118)"/>
  <text x="480" y="122" text-anchor="middle" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="22" font-weight="800" fill="{t["text"]}">{m["current_streak"]}d</text>
  <text x="480" y="138" text-anchor="middle" font-family="'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace" font-size="9.5" fill="{t["pink"]}">CURRENT</text>
  <text x="354" y="186" font-family="'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace" font-size="11" fill="{t["muted"]}">LONGEST: <tspan fill="{t["amber"]}">{m["longest_streak"]}d</tspan></text>
  <text x="606" y="186" text-anchor="end" font-family="'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace" font-size="11" fill="{t["muted"]}">ACTIVE: <tspan fill="{t["green"]}">{m["active_pct"]}%</tspan></text>
  <text x="480" y="214" text-anchor="middle" font-family="'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace" font-size="10.5" fill="{t["muted"]}">REPOS: <tspan fill="{t["text"]}">{m["repo_count"]}</tspan>   ·   PRs (1y): <tspan fill="{t["cyan"]}">{m["pr_count"]}</tspan></text>

  <!-- Panel 3: Live Top Languages -->
  <rect x="646" y="38" width="296" height="190" rx="8" fill="{t["panel"]}" stroke="{t["amber"]}" stroke-opacity="0.45" stroke-width="1"/>
  <text x="664" y="58" font-family="'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace" font-size="11" font-weight="700" fill="{t["amber"]}">03 // LIVE TOP LANGUAGES</text>
  {"".join(lang_rows)}
  {sheen_svg}
  <text x="664" y="218" font-family="'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace" font-size="10" fill="{t["muted"]}">Owned non-fork repositories</text>
</svg>
"""


def render_waveform_svg(m: dict, mode: str) -> str:
    """Render the 31-Day Contribution Oscilloscope HUD SVG with scanner beam."""
    t = THEMES[mode]
    last31 = m["last31"]
    if not last31:
        last31 = [("N/A", 0)]

    max_v = max([c for _, c in last31] + [1])
    sum_31 = sum(c for _, c in last31)

    x_start, x_end = 44.0, 916.0
    y_top, y_bot = 56.0, 152.0
    span_x = (x_end - x_start) / max(1, len(last31) - 1)

    coords = []
    dots = []
    peak_coords = None
    for i, (_, count) in enumerate(last31):
        px = round(x_start + i * span_x, 1)
        py = round(y_bot - (count / max_v) * (y_bot - y_top), 1)
        coords.append(f"{px},{py}")
        is_peak = count == max_v and count > 0
        if is_peak and peak_coords is None:
            peak_coords = (px, py)
        dot_col = t["pink"] if is_peak else t["cyan"]
        dots.append(f'<circle cx="{px}" cy="{py}" r="3.2" fill="{dot_col}"/>')

    peak_sonar = ""
    if peak_coords is not None:
        pkx, pky = peak_coords
        peak_sonar = (
            f'<circle cx="{pkx}" cy="{pky}" r="4" fill="none" stroke="{t["pink"]}" stroke-width="1.4" opacity="0">'
            f'<animate attributeName="r" values="4;14" dur="4.4s" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values="0.85;0" dur="4.4s" repeatCount="indefinite"/></circle>'
        )

    line_str = " ".join(coords)
    area_str = f"{x_start},{y_bot} {line_str} {x_end},{y_bot}"

    first_d = html.escape(last31[0][0][5:])
    mid_d = html.escape(last31[len(last31) // 2][0][5:])
    last_d = html.escape(last31[-1][0][5:])

    return f"""<svg width="960" height="195" viewBox="0 0 960 195" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="waveArea_{mode}" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{t["wave_top"]}" stop-opacity="0.34"/>
      <stop offset="100%" stop-color="{t["wave_bot"]}" stop-opacity="0.03"/>
    </linearGradient>
  </defs>
  <path d="M12,1 L948,1 L959,12 L959,183 L948,194 L12,194 L1,183 L1,12 Z" fill="{t["bg"]}" stroke="{t["border"]}" stroke-width="1.2"/>
  <text x="24" y="28" font-family="'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace" font-size="11" font-weight="700" fill="{t["cyan"]}">CONTRIBUTION OSCILLOSCOPE // LAST {len(last31)} DAYS</text>
  <text x="936" y="28" text-anchor="end" font-family="'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace" font-size="10.5" fill="{t["muted"]}">PEAK: <tspan fill="{t["pink"]}">{max_v}/day</tspan>   ·   TOTAL: <tspan fill="{t["amber"]}">{sum_31}</tspan></text>

  <line x1="44" y1="56" x2="916" y2="56" stroke="{t["border"]}" stroke-opacity="0.5" stroke-dasharray="3,3"/>
  <line x1="44" y1="104" x2="916" y2="104" stroke="{t["border"]}" stroke-opacity="0.5" stroke-dasharray="3,3"/>
  <line x1="44" y1="152" x2="916" y2="152" stroke="{t["border"]}" stroke-width="1"/>

  <polygon points="{area_str}" fill="url(#waveArea_{mode})"/>
  <polyline points="{line_str}" fill="none" stroke="{t["cyan"]}" stroke-width="2.2" stroke-linejoin="round"/>
  {"".join(dots)}
  {peak_sonar}
  <line x1="44" y1="48" x2="44" y2="152" stroke="{t["amber"]}" stroke-width="1.4" opacity="0.45">
    <animate attributeName="x1" values="44;916;44" dur="14s" repeatCount="indefinite"/>
    <animate attributeName="x2" values="44;916;44" dur="14s" repeatCount="indefinite"/>
  </line>

  <text x="44" y="174" font-family="'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace" font-size="10" fill="{t["muted"]}">{first_d}</text>
  <text x="480" y="174" text-anchor="middle" font-family="'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace" font-size="10" fill="{t["muted"]}">{mid_d}</text>
  <text x="916" y="174" text-anchor="end" font-family="'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace" font-size="10" fill="{t["green"]}">{last_d} (latest)</text>
</svg>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Tokyo Synthwave HUD telemetry SVGs")
    parser.add_argument("--user", required=True, help="GitHub username")
    parser.add_argument("--out", required=True, help="Output directory")
    args = parser.parse_args()

    token = os.environ.get("GH_STATS_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        print("Error: GH_STATS_TOKEN or GITHUB_TOKEN must be set.", file=sys.stderr)
        return 1

    try:
        user = fetch_github_stats(args.user, token)
    except (urllib.error.URLError, RuntimeError, TimeoutError) as exc:
        print(f"Error fetching GitHub GraphQL stats: {exc}", file=sys.stderr)
        return 1

    metrics = compute_metrics(user)
    out_dir = pathlib.Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    for mode in ("dark", "light"):
        (out_dir / f"synth-telemetry-{mode}.svg").write_text(
            render_telemetry_svg(metrics, mode), encoding="utf-8"
        )
        (out_dir / f"synth-waveform-{mode}.svg").write_text(
            render_waveform_svg(metrics, mode), encoding="utf-8"
        )

    print(
        f"Generated Tokyo Synthwave telemetry SVGs for @{args.user}: "
        f"7d={metrics['weekly_total']}, streak={metrics['current_streak']}d, "
        f"langs={len(metrics['top_langs'])}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
