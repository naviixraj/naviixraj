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
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
}
"""


def fetch_contributions(username: str, token: str) -> tuple[str, list[tuple[str, int]]]:
    """Fetch the last 30 days of contribution counts for a GitHub user."""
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
    days: list[tuple[str, int]] = []
    for week in user["contributionsCollection"]["contributionCalendar"]["weeks"]:
        for day in week["contributionDays"]:
            days.append((day["date"], int(day["contributionCount"])))

    return display_name, days[-30:]


def catmull_rom_path(points: list[tuple[float, float]]) -> str:
    """Convert (x, y) points into a smooth SVG cubic Bezier path."""
    if len(points) < 2:
        return ""
    d = [f"M {points[0][0]:.2f} {points[0][1]:.2f}"]
    for i in range(len(points) - 1):
        p0 = points[i - 1] if i > 0 else points[i]
        p1 = points[i]
        p2 = points[i + 1]
        p3 = points[i + 2] if i + 2 < len(points) else points[i + 1]

        c1x = p1[0] + (p2[0] - p0[0]) / 6.0
        c1y = p1[1] + (p2[1] - p0[1]) / 6.0
        c2x = p2[0] - (p3[0] - p1[0]) / 6.0
        c2y = p2[1] - (p3[1] - p1[1]) / 6.0
        d.append(f"C {c1x:.2f} {c1y:.2f}, {c2x:.2f} {c2y:.2f}, {p2[0]:.2f} {p2[1]:.2f}")
    return " ".join(d)


def build_svg(display_name: str, days: list[tuple[str, int]]) -> str:
    """Render an animated dark-mode SVG contribution graph."""
    width, height = 860, 300
    pad_left, pad_right = 56, 28
    pad_top, pad_bottom = 52, 48
    plot_w = width - pad_left - pad_right
    plot_h = height - pad_top - pad_bottom

    counts = [c for _, c in days]
    max_val = max(counts) if counts else 10
    y_max = max(10, ((max_val + 9) // 10) * 10)

    points: list[tuple[float, float]] = []
    n = max(1, len(days) - 1)
    for idx, (_, count) in enumerate(days):
        x = pad_left + (idx / n) * plot_w
        y = pad_top + plot_h - (count / y_max) * plot_h
        points.append((x, y))

    line_path = catmull_rom_path(points)
    area_path = (
        f"{line_path} L {points[-1][0]:.2f} {pad_top + plot_h:.2f} "
        f"L {points[0][0]:.2f} {pad_top + plot_h:.2f} Z"
    )

    grid_lines = []
    y_ticks = 5
    for step in range(y_ticks + 1):
        val = int((y_max / y_ticks) * step)
        y = pad_top + plot_h - (step / y_ticks) * plot_h
        grid_lines.append(
            f'<line x1="{pad_left}" y1="{y:.1f}" x2="{width - pad_right}" y2="{y:.1f}" '
            f'stroke="#21262d" stroke-dasharray="3 3" stroke-width="1" />'
            f'<text x="{pad_left - 10}" y="{y + 4:.1f}" fill="#8b949e" font-size="11" '
            f'text-anchor="end" font-family="Segoe UI, Ubuntu, sans-serif">{val}</text>'
        )

    x_labels = []
    dots = []
    for idx, ((date_str, count), (x, y)) in enumerate(zip(days, points)):
        day_num = datetime.strptime(date_str, "%Y-%m-%d").strftime("%d").lstrip("0")
        x_labels.append(
            f'<text x="{x:.1f}" y="{height - 20}" fill="#8b949e" font-size="10.5" '
            f'text-anchor="middle" font-family="Segoe UI, Ubuntu, sans-serif">{day_num}</text>'
        )
        delay = idx * 0.08
        dots.append(
            f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3.5" fill="#ffffff" stroke="#39d353" stroke-width="1.5">'
            f'<animate attributeName="r" values="3;4.8;3" dur="2.4s" begin="{delay:.2f}s" repeatCount="indefinite" />'
            f'<title>{date_str}: {count} contributions</title>'
            f"</circle>"
        )

    last_x, last_y = points[-1]
    total_30d = sum(counts)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" fill="none">
  <defs>
    <linearGradient id="areaGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#39d353" stop-opacity="0.35" />
      <stop offset="100%" stop-color="#39d353" stop-opacity="0.0" />
    </linearGradient>
    <linearGradient id="lineGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#2ea043" />
      <stop offset="50%" stop-color="#39d353" />
      <stop offset="100%" stop-color="#56d364" />
    </linearGradient>
    <filter id="neonGlow" x="-20%" y="-20%" width="140%" height="140%">
      <feGaussianBlur stdDeviation="3" result="blur" />
      <feMerge>
        <feMergeNode in="blur" />
        <feMergeNode in="SourceGraphic" />
      </feMerge>
    </filter>
  </defs>

  <style>
    .draw-line {{
      stroke-dasharray: 2400;
      stroke-dashoffset: 2400;
      animation: draw 2.8s ease-out forwards;
    }}
    @keyframes draw {{
      to {{
        stroke-dashoffset: 0;
      }}
    }}
  </style>

  <rect width="{width}" height="{height}" rx="10" fill="#0d1117" stroke="#30363d" stroke-width="1" />

  <text x="{pad_left}" y="28" fill="#f0f6fc" font-size="15" font-weight="600" font-family="Segoe UI, Ubuntu, sans-serif">
    {display_name}'s Contribution Activity (Last 30 Days)
  </text>
  <text x="{width - pad_right}" y="28" fill="#39d353" font-size="13" font-weight="600" text-anchor="end" font-family="Segoe UI, Ubuntu, sans-serif">
    {total_30d} contributions
  </text>

  {"".join(grid_lines)}
  {"".join(x_labels)}

  <path d="{area_path}" fill="url(#areaGrad)" />

  <path id="contribPath" class="draw-line" d="{line_path}" stroke="url(#lineGrad)" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" filter="url(#neonGlow)" />

  {"".join(dots)}

  <!-- Traveling glowing pulse along the contribution curve -->
  <circle r="5" fill="#56d364" filter="url(#neonGlow)">
    <animateMotion dur="5s" repeatCount="indefinite" path="{line_path}" />
  </circle>

  <!-- Live beacon on today's point -->
  <circle cx="{last_x:.2f}" cy="{last_y:.2f}" r="6" fill="none" stroke="#39d353" stroke-width="2">
    <animate attributeName="r" values="4;13;4" dur="2s" repeatCount="indefinite" />
    <animate attributeName="opacity" values="0.9;0;0.9" dur="2s" repeatCount="indefinite" />
  </circle>
</svg>
"""


def main() -> int:
    username = os.environ.get("GITHUB_USERNAME", "naviixraj")
    token = os.environ.get("GITHUB_TOKEN", "")
    out_path = os.environ.get("OUTPUT_PATH", "profile/activity-graph.svg")

    if not token:
        print("GITHUB_TOKEN is required", file=sys.stderr)
        return 1

    display_name, days = fetch_contributions(username, token)
    svg = build_svg(display_name, days)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(svg)

    print(f"Generated {out_path} ({len(days)} days, {sum(c for _, c in days)} contributions)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
