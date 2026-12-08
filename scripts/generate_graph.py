"""Generate an animated SVG contribution activity graph from GitHub GraphQL data."""

import json
import os
import sys
import urllib.request
from datetime import datetime


GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    name
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
            contributionLevel
          }
        }
      }
    }
  }
}
"""


def fetch_contributions(username: str, token: str) -> tuple[str, int, list[tuple[str, int]], list[list[dict]]]:
    """Fetch total contributions, last 30 days, and full 53-week calendar for a GitHub user."""
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "naviixraj-profile-graph",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    if "errors" in data:
        raise RuntimeError(f"GraphQL error: {data['errors']}")

    user = data["data"]["user"]
    display_name = user.get("name") or username
    calendar = user["contributionsCollection"]["contributionCalendar"]
    total_contributions = int(calendar["totalContributions"])

    level_map = {
        "NONE": 0,
        "FIRST_QUARTILE": 1,
        "SECOND_QUARTILE": 2,
        "THIRD_QUARTILE": 3,
        "FOURTH_QUARTILE": 4,
    }

    days: list[tuple[str, int]] = []
    weeks_out: list[list[dict]] = []
    for week in calendar["weeks"]:
        w_days = []
        for day in week["contributionDays"]:
            cnt = int(day["contributionCount"])
            days.append((day["date"], cnt))
            w_days.append({
                "date": day["date"],
                "count": cnt,
                "level": level_map.get(day.get("contributionLevel", "NONE"), 0),
            })
        weeks_out.append(w_days)

    return display_name, total_contributions, days[-30:], weeks_out


def clamp(val: float, low: float, high: float) -> float:
    return max(low, min(high, val))


def catmull_rom_path(points: list[tuple[float, float]], y_min: float, y_max: float) -> str:
    """Convert (x, y) points into a smooth SVG cubic Bezier path clamped to plot bounds."""
    if len(points) < 2:
        return ""
    d = [f"M {points[0][0]:.2f} {points[0][1]:.2f}"]
    for i in range(len(points) - 1):
        p0 = points[i - 1] if i > 0 else points[i]
        p1 = points[i]
        p2 = points[i + 1]
        p3 = points[i + 2] if i + 2 < len(points) else points[i + 1]

        c1x = p1[0] + (p2[0] - p0[0]) / 6.0
        c1y = clamp(p1[1] + (p2[1] - p0[1]) / 6.0, y_min, y_max)
        c2x = p2[0] - (p3[0] - p1[0]) / 6.0
        c2y = clamp(p2[1] - (p3[1] - p1[1]) / 6.0, y_min, y_max)
        d.append(f"C {c1x:.2f} {c1y:.2f}, {c2x:.2f} {c2y:.2f}, {p2[0]:.2f} {p2[1]:.2f}")
    return " ".join(d)


def build_svg(display_name: str, total_contributions: int, days: list[tuple[str, int]]) -> str:
    """Render an animated dark-mode SVG contribution graph."""
    width, height = 880, 320
    pad_left, pad_right = 54, 28
    pad_top, pad_bottom = 64, 52
    plot_w = width - pad_left - pad_right
    plot_h = height - pad_top - pad_bottom
    baseline_y = pad_top + plot_h

    counts = [c for _, c in days]
    max_val = max(counts) if counts else 10
    y_max = max(10, ((max_val + 9) // 10) * 10)

    points: list[tuple[float, float]] = []
    n = max(1, len(days) - 1)
    for idx, (_, count) in enumerate(days):
        x = pad_left + (idx / n) * plot_w
        y = pad_top + plot_h - (count / y_max) * plot_h
        points.append((x, y))

    line_path = catmull_rom_path(points, pad_top, baseline_y)
    area_path = (
        f"{line_path} L {points[-1][0]:.2f} {baseline_y:.2f} "
        f"L {points[0][0]:.2f} {baseline_y:.2f} Z"
    )

    grid_lines = []
    y_ticks = 5
    for step in range(y_ticks + 1):
        val = int((y_max / y_ticks) * step)
        y = pad_top + plot_h - (step / y_ticks) * plot_h
        stroke = "#30363d" if step == 0 else "#1c2128"
        grid_lines.append(
            f'<line x1="{pad_left}" y1="{y:.1f}" x2="{width - pad_right}" y2="{y:.1f}" '
            f'stroke="{stroke}" stroke-dasharray="{"none" if step == 0 else "3 4"}" stroke-width="1" />'
            f'<text x="{pad_left - 10}" y="{y + 4:.1f}" fill="#8b949e" font-size="11" '
            f'text-anchor="end" font-family="Segoe UI, Ubuntu, sans-serif">{val}</text>'
        )

    x_labels = []
    dots = []
    peak_idx = counts.index(max_val) if counts else 0

    for idx, ((date_str, count), (x, y)) in enumerate(zip(days, points)):
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        day_num = dt.strftime("%d").lstrip("0")
        label = f"{dt.strftime('%b')} {day_num}" if (idx == 0 or day_num == "1" or idx == len(days) - 1) else day_num
        label_color = "#c9d1d9" if (idx == 0 or day_num == "1" or idx == len(days) - 1) else "#6e7681"

        x_labels.append(
            f'<line x1="{x:.1f}" y1="{pad_top}" x2="{x:.1f}" y2="{baseline_y}" stroke="#161b22" stroke-width="1" />'
            f'<text x="{x:.1f}" y="{height - 22}" fill="{label_color}" font-size="10.5" '
            f'text-anchor="middle" font-family="Segoe UI, Ubuntu, sans-serif">{label}</text>'
        )
        delay = idx * 0.07
        dot_fill = "#56d364" if idx == peak_idx else "#ffffff"
        dots.append(
            f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3.4" fill="{dot_fill}" stroke="#39d353" stroke-width="1.6">'
            f'<animate attributeName="r" values="2.8;4.6;2.8" dur="2.6s" begin="{delay:.2f}s" repeatCount="indefinite" />'
            f'<title>{date_str}: {count} contributions</title>'
            f"</circle>"
        )

    peak_x, peak_y = points[peak_idx]
    last_x, last_y = points[-1]
    today_count = counts[-1] if counts else 0

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" fill="none">
  <defs>
    <linearGradient id="areaGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#39d353" stop-opacity="0.38" />
      <stop offset="70%" stop-color="#2ea043" stop-opacity="0.08" />
      <stop offset="100%" stop-color="#39d353" stop-opacity="0.0" />
    </linearGradient>
    <linearGradient id="lineGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#2ea043" />
      <stop offset="50%" stop-color="#39d353" />
      <stop offset="100%" stop-color="#7ee787" />
    </linearGradient>
    <filter id="neonGlow" x="-20%" y="-20%" width="140%" height="140%">
      <feGaussianBlur stdDeviation="3.2" result="blur" />
      <feMerge>
        <feMergeNode in="blur" />
        <feMergeNode in="SourceGraphic" />
      </feMerge>
    </filter>
  </defs>

  <style>
    .draw-line {{
      stroke-dasharray: 2600;
      stroke-dashoffset: 2600;
      animation: draw 2.4s ease-out forwards;
    }}
    @keyframes draw {{
      to {{
        stroke-dashoffset: 0;
      }}
    }}
  </style>

  <rect width="{width}" height="{height}" rx="12" fill="#0d1117" stroke="#30363d" stroke-width="1" />

  <!-- Header -->
  <text x="{pad_left}" y="30" fill="#f0f6fc" font-size="15.5" font-weight="600" font-family="Segoe UI, Ubuntu, sans-serif">
    {display_name}'s Contribution Activity
  </text>
  <text x="{pad_left}" y="46" fill="#8b949e" font-size="11.5" font-family="Segoe UI, Ubuntu, sans-serif">
    Last 30 days • Current year total
  </text>

  <!-- Live Total & Today Pill -->
  <rect x="{width - pad_right - 236}" y="16" width="236" height="28" rx="14" fill="#161b22" stroke="#30363d" stroke-width="1" />
  <circle cx="{width - pad_right - 220}" cy="30" r="4" fill="#39d353">
    <animate attributeName="opacity" values="1;0.3;1" dur="1.6s" repeatCount="indefinite" />
  </circle>
  <text x="{width - pad_right - 208}" y="34" fill="#f0f6fc" font-size="12" font-weight="600" font-family="Segoe UI, Ubuntu, sans-serif">
    {total_contributions:,} total  •  {today_count} today
  </text>

  {"".join(x_labels)}
  {"".join(grid_lines)}

  <path d="{area_path}" fill="url(#areaGrad)" />

  <path id="contribPath" class="draw-line" d="{line_path}" stroke="url(#lineGrad)" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" filter="url(#neonGlow)" />

  {"".join(dots)}

  <!-- Peak Callout Badge -->
  <rect x="{peak_x - 32:.1f}" y="{max(pad_top - 22, peak_y - 28):.1f}" width="64" height="19" rx="9" fill="#161b22" stroke="#39d353" stroke-width="1" />
  <text x="{peak_x:.1f}" y="{max(pad_top - 9, peak_y - 15):.1f}" fill="#7ee787" font-size="10.5" font-weight="600" text-anchor="middle" font-family="Segoe UI, Ubuntu, sans-serif">
    Peak: {max_val}
  </text>

  <!-- Traveling glowing pulse along the contribution curve -->
  <circle r="5" fill="#7ee787" filter="url(#neonGlow)">
    <animateMotion dur="5s" repeatCount="indefinite" path="{line_path}" />
  </circle>

  <!-- Live beacon on today's point -->
  <circle cx="{last_x:.2f}" cy="{last_y:.2f}" r="6" fill="none" stroke="#39d353" stroke-width="2">
    <animate attributeName="r" values="4;13;4" dur="2s" repeatCount="indefinite" />
    <animate attributeName="opacity" values="0.9;0;0.9" dur="2s" repeatCount="indefinite" />
  </circle>
</svg>
"""


def compute_streak(weeks: list[list[dict]]) -> tuple[int, str, int, str, str, int, str]:
    """Compute total contributions, current streak, and longest streak from calendar weeks."""
    all_days = [d for w in weeks for d in w]
    if not all_days:
        return 0, "", 0, "", "", 0, ""

    total = sum(d["count"] for d in all_days)
    first_active = next((d["date"] for d in all_days if d["count"] > 0), all_days[0]["date"])

    # Current streak (walk backwards from today; allow today=0 if yesterday>0)
    curr_len = 0
    curr_end = all_days[-1]["date"]
    idx = len(all_days) - 1
    if all_days[idx]["count"] == 0 and idx > 0 and all_days[idx - 1]["count"] > 0:
        idx -= 1
        curr_end = all_days[idx]["date"]
    curr_start = curr_end
    while idx >= 0 and all_days[idx]["count"] > 0:
        curr_start = all_days[idx]["date"]
        curr_len += 1
        idx -= 1

    # Longest streak
    best_len = 0
    best_start = all_days[0]["date"]
    best_end = all_days[0]["date"]
    run_len = 0
    run_start = ""
    for d in all_days:
        if d["count"] > 0:
            if run_len == 0:
                run_start = d["date"]
            run_len += 1
            if run_len >= best_len:
                best_len = run_len
                best_start = run_start
                best_end = d["date"]
        else:
            run_len = 0

    def fmt(ds: str) -> str:
        return datetime.strptime(ds, "%Y-%m-%d").strftime("%b %d").replace(" 0", " ")

    first_fmt = datetime.strptime(first_active, "%Y-%m-%d").strftime("%b %d, %Y").replace(" 0", " ")
    curr_range = f"{fmt(curr_start)} - {fmt(curr_end)}" if curr_len > 0 else "No active streak"
    best_range = f"{fmt(best_start)} - {fmt(best_end)}" if best_len > 0 else "-"
    return total, f"{first_fmt} - Present", curr_len, curr_range, best_len, best_range


def build_streak_svg(weeks: list[list[dict]]) -> str:
    """Render a transparent dark-mode SVG streak card matching GitHub Analytics."""
    total, total_range, curr_len, curr_range, best_len, best_range = compute_streak(weeks)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="495" height="195" viewBox="0 0 495 195" fill="none">
  <rect width="495" height="195" rx="4.5" fill="none" />
  <line x1="165" y1="28" x2="165" y2="170" stroke="#30363d" stroke-width="1" />
  <line x1="330" y1="28" x2="330" y2="170" stroke="#30363d" stroke-width="1" />

  <!-- Total Contributions -->
  <text x="82.5" y="78" fill="#f0f6fc" font-size="28" font-weight="700" text-anchor="middle" font-family="Segoe UI, Ubuntu, sans-serif">{total:,}</text>
  <text x="82.5" y="114" fill="#f0f6fc" font-size="13.5" font-weight="600" text-anchor="middle" font-family="Segoe UI, Ubuntu, sans-serif">Total Contributions</text>
  <text x="82.5" y="140" fill="#8b949e" font-size="11.5" text-anchor="middle" font-family="Segoe UI, Ubuntu, sans-serif">{total_range}</text>

  <!-- Current Streak -->
  <circle cx="247.5" cy="70" r="38" stroke="#f78166" stroke-width="5" fill="none" />
  <circle cx="247.5" cy="32" r="11" fill="#0d1117" />
  <path d="M247.5 22c0 0 5.5 4.8 5.5 9.2a5.5 5.5 0 1 1-11 0c0-2.1 1-4.3 2.5-6 0 1.8 1.1 2.8 1.9 2.8 0-2.5 1.1-6 1.1-6z" fill="#f78166" />
  <text x="247.5" y="79" fill="#f0f6fc" font-size="26" font-weight="700" text-anchor="middle" font-family="Segoe UI, Ubuntu, sans-serif">{curr_len}</text>
  <text x="247.5" y="132" fill="#f78166" font-size="13.5" font-weight="700" text-anchor="middle" font-family="Segoe UI, Ubuntu, sans-serif">Current Streak</text>
  <text x="247.5" y="156" fill="#8b949e" font-size="11.5" text-anchor="middle" font-family="Segoe UI, Ubuntu, sans-serif">{curr_range}</text>

  <!-- Longest Streak -->
  <text x="412.5" y="78" fill="#f0f6fc" font-size="28" font-weight="700" text-anchor="middle" font-family="Segoe UI, Ubuntu, sans-serif">{best_len}</text>
  <text x="412.5" y="114" fill="#f0f6fc" font-size="13.5" font-weight="600" text-anchor="middle" font-family="Segoe UI, Ubuntu, sans-serif">Longest Streak</text>
  <text x="412.5" y="140" fill="#8b949e" font-size="11.5" text-anchor="middle" font-family="Segoe UI, Ubuntu, sans-serif">{best_range}</text>
</svg>
"""


def main() -> int:
    username = os.environ.get("GITHUB_USERNAME", "naviixraj")
    token = os.environ.get("GITHUB_TOKEN", "")
    out_path = os.environ.get("OUTPUT_PATH", "profile/activity-graph.svg")
    streak_path = os.environ.get("STREAK_OUTPUT_PATH", "profile/streak.svg")
    json_path = os.environ.get("JSON_OUTPUT_PATH", "docs/contributions.json")

    if not token:
        print("GITHUB_TOKEN is required", file=sys.stderr)
        return 1

    display_name, total_contributions, days, weeks = fetch_contributions(username, token)
    svg = build_svg(display_name, total_contributions, days)
    streak_svg = build_streak_svg(weeks)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(svg)

    os.makedirs(os.path.dirname(streak_path), exist_ok=True)
    with open(streak_path, "w", encoding="utf-8") as f:
        f.write(streak_svg)

    os.makedirs(os.path.dirname(json_path), exist_ok=True)
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "username": username,
                "name": display_name,
                "totalContributions": total_contributions,
                "weeks": weeks,
            },
            f,
            separators=(",", ":"),
        )

    print(f"Generated {out_path}, {streak_path} & {json_path} ({total_contributions} total, {len(days)} days)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
