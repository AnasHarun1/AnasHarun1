#!/usr/bin/env python3
"""
AnasHarun Studio — Living Desk Window SVG Generator
Zero external dependencies (Python 3 stdlib only).
Generates adaptive `assets/studio-light.svg` and `assets/studio-dark.svg`
synced to real WIB time (UTC+7), optional live weather, and GitHub stats.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

USERNAME = os.environ.get("GITHUB_USERNAME", "AnasHarun1")
DISPLAY_NAME = "AnasHarun"
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
# Default coordinates: Central Java / Semarang (UTC+7). Override via env if desired.
WEATHER_LAT = os.environ.get("WEATHER_LAT", "-6.9667")
WEATHER_LON = os.environ.get("WEATHER_LON", "110.4167")

ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"


def fetch_json(url: str, headers: dict[str, str] | None = None, body: bytes | None = None, timeout: int = 8):
    req = urllib.request.Request(url, data=body, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_github_stats() -> tuple[int, list[str]]:
    """Fetch 90-day / yearly contributions and top languages via GitHub API."""
    commits_count = 0
    top_langs: list[str] = []

    # 1) Try GraphQL API when GITHUB_TOKEN is available (in GitHub Actions)
    if GITHUB_TOKEN:
        query = """
        query($login: String!) {
          user(login: $login) {
            contributionsCollection {
              contributionCalendar { totalContributions }
            }
            repositories(first: 40, ownerAffiliations: OWNER, isFork: false, orderBy: {field: UPDATED_AT, direction: DESC}) {
              nodes {
                languages(first: 6, orderBy: {field: SIZE, direction: DESC}) {
                  edges { size node { name } }
                }
              }
            }
          }
        }
        """
        try:
            payload = json.dumps({"query": query, "variables": {"login": USERNAME}}).encode("utf-8")
            data = fetch_json(
                "https://api.github.com/graphql",
                headers={
                    "Authorization": f"Bearer {GITHUB_TOKEN}",
                    "Content-Type": "application/json",
                    "User-Agent": "AnasHarun-Studio-Generator",
                },
                body=payload,
            )
            user = (data.get("data") or {}).get("user") or {}
            cal = ((user.get("contributionsCollection") or {}).get("contributionCalendar")) or {}
            commits_count = int(cal.get("totalContributions") or 0)

            lang_totals: dict[str, int] = {}
            for repo in (user.get("repositories") or {}).get("nodes") or []:
                for edge in (repo.get("languages") or {}).get("edges") or []:
                    name = (edge.get("node") or {}).get("name")
                    size = int(edge.get("size") or 0)
                    if name:
                        lang_totals[name] = lang_totals.get(name, 0) + size
            top_langs = [k.upper() for k, _ in sorted(lang_totals.items(), key=lambda kv: kv[1], reverse=True)[:4]]
        except Exception:
            pass

    # 2) Public REST API fallback for languages (works without token)
    if not top_langs:
        try:
            repos = fetch_json(
                f"https://api.github.com/users/{USERNAME}/repos?per_page=30&sort=updated",
                headers={"User-Agent": "AnasHarun-Studio-Generator"},
            )
            lang_counts: dict[str, int] = {}
            for r in repos:
                if not r.get("fork") and r.get("language"):
                    lang = str(r["language"]).upper()
                    lang_counts[lang] = lang_counts.get(lang, 0) + 1
            top_langs = [k for k, _ in sorted(lang_counts.items(), key=lambda kv: kv[1], reverse=True)[:4]]
        except Exception:
            pass

    if not top_langs:
        top_langs = ["TYPESCRIPT", "PYTHON", "PHP", "GO"]

    return commits_count, top_langs


def check_is_raining() -> bool:
    """Check current WMO weather code via Open-Meteo (free, no API key)."""
    try:
        url = f"https://api.open-meteo.com/v1/forecast?latitude={WEATHER_LAT}&longitude={WEATHER_LON}&current=weather_code"
        data = fetch_json(url, headers={"User-Agent": "AnasHarun-Studio-Generator"}, timeout=6)
        code = int((data.get("current") or {}).get("weather_code") or 0)
        # WMO rain / drizzle / thunderstorm codes: 51-67, 80-82, 95-99
        return (51 <= code <= 67) or (80 <= code <= 82) or (95 <= code <= 99)
    except Exception:
        return False


def get_wib_context() -> tuple[str, str, float, float]:
    """Return (mood, time_str_wib, hour_deg, min_deg)."""
    wib = timezone(timedelta(hours=7))
    now = datetime.now(wib)
    h, m = now.hour, now.minute
    time_str = f"{h:02d}:{m:02d} WIB"
    hour_deg = ((h % 12) + m / 60.0) * 30.0
    min_deg = m * 6.0

    forced_mood = os.environ.get("STUDIO_MOOD", "").strip().lower()
    if forced_mood in ("morning", "sunset", "rain", "night"):
        return forced_mood, time_str, hour_deg, min_deg

    raining = check_is_raining()
    if 18 <= h or h < 5:
        mood = "night"
    elif raining:
        mood = "rain"
    elif 15 <= h < 18:
        mood = "sunset"
    else:
        mood = "morning"

    return mood, time_str, hour_deg, min_deg


def build_rain_streaks() -> str:
    lines: list[str] = []
    for i in range(18):
        x = 58 + (i * 20)
        y = 26 + ((i * 19) % 45)
        dur = f"{0.7 + (i % 4) * 0.14:.2f}"
        delay = f"{(i * 0.11) % 1.1:.2f}"
        lines.append(
            f'<line x1="{x}" y1="{y}" x2="{x - 6}" y2="{y + 18}" stroke="#bae6fd" '
            f'stroke-width="1.2" stroke-linecap="round" style="animation: rainFall {dur}s linear {delay}s infinite;" />'
        )
    lines.append('<ellipse cx="145" cy="75" rx="2" ry="3.5" fill="#e0f2fe" class="glass-drop-1" />')
    lines.append('<ellipse cx="310" cy="60" rx="1.8" ry="3.2" fill="#e0f2fe" class="glass-drop-2" />')
    return "\n              ".join(lines)


def render_svg(is_dark: bool, mood: str, time_str: str, hour_deg: float, min_deg: float, commits: int, langs: list[str]) -> str:
    palettes = {
        "morning": {
            "skyTop": "#7dd3fc", "skyMid": "#bae6fd", "skyBot": "#fef3c7",
            "orbX": 150, "orbY": 82, "orbR": 22, "orbColor": "#fde68a",
            "mtFar": "#82adc9", "cityCol": "#567892", "treeCol": "#3f637a", "cityLights": False,
            "wallTop": "#1e2126" if is_dark else "#f6f3ec",
            "wallBot": "#171a1f" if is_dark else "#ede7dc",
            "frameCol": "#2d313a" if is_dark else "#ded7c9",
            "sillCol": "#383d47" if is_dark else "#e7e1d4",
            "deskTop": "#4a3a2d" if is_dark else "#c9a682",
            "deskBevel": "#5d4a3a" if is_dark else "#d9ba99",
            "deskFront": "#2d231b" if is_dark else "#9c7b59",
            "deskSeam": "#1f1812" if is_dark else "#7f6245",
            "sunbeamOp": 0.17, "sunbeamCol": "#fef08a",
            "lampOp": 0.0, "screenGlowOp": 0.07,
            "textMain": "#f1f5f9" if is_dark else "#1f2328",
            "textSub": "#94a3b8" if is_dark else "#5c574f",
            "accent": "#c26d4a",
            "moodLabel": "MORNING COFFEE",
        },
        "sunset": {
            "skyTop": "#3b2d5c", "skyMid": "#b5546d", "skyBot": "#f7a065",
            "orbX": 262, "orbY": 148, "orbR": 28, "orbColor": "#fde047",
            "mtFar": "#5c3861", "cityCol": "#32203d", "treeCol": "#24162e", "cityLights": True,
            "wallTop": "#1d1921" if is_dark else "#f4ece3",
            "wallBot": "#151219" if is_dark else "#e7dacd",
            "frameCol": "#312a38" if is_dark else "#d8c8b8",
            "sillCol": "#3d3445" if is_dark else "#e2d4c5",
            "deskTop": "#423026" if is_dark else "#ba926d",
            "deskBevel": "#574134" if is_dark else "#cca47f",
            "deskFront": "#261b15" if is_dark else "#8c694a",
            "deskSeam": "#19110d" if is_dark else "#6e5137",
            "sunbeamOp": 0.22, "sunbeamCol": "#fb923c",
            "lampOp": 0.38, "screenGlowOp": 0.16,
            "textMain": "#f5efe8" if is_dark else "#231d19",
            "textSub": "#a89f96" if is_dark else "#63564c",
            "accent": "#d97706",
            "moodLabel": "GOLDEN HOUR",
        },
        "rain": {
            "skyTop": "#1e293b", "skyMid": "#334155", "skyBot": "#475569",
            "orbX": 0, "orbY": 0, "orbR": 0, "orbColor": "transparent",
            "mtFar": "#273549", "cityCol": "#172030", "treeCol": "#111826", "cityLights": True,
            "wallTop": "#171b22" if is_dark else "#e7eaef",
            "wallBot": "#11151b" if is_dark else "#d9dee6",
            "frameCol": "#262d38" if is_dark else "#c6cdd8",
            "sillCol": "#313a47" if is_dark else "#d2d8e2",
            "deskTop": "#372e28" if is_dark else "#a38971",
            "deskBevel": "#4a3e36" if is_dark else "#b59b83",
            "deskFront": "#211b17" if is_dark else "#7b6451",
            "deskSeam": "#14100e" if is_dark else "#5e4c3d",
            "sunbeamOp": 0.0, "sunbeamCol": "transparent",
            "lampOp": 0.56, "screenGlowOp": 0.24,
            "textMain": "#e6edf3" if is_dark else "#1c2430",
            "textSub": "#8b95a5" if is_dark else "#525f73",
            "accent": "#38bdf8",
            "moodLabel": "RAINY DEEP FOCUS",
        },
        "night": {
            "skyTop": "#070b14", "skyMid": "#0f172a", "skyBot": "#1e293b",
            "orbX": 288, "orbY": 66, "orbR": 15, "orbColor": "#f8fafc",
            "mtFar": "#0d1526", "cityCol": "#090e1a", "treeCol": "#050810", "cityLights": True,
            "wallTop": "#141720", "wallBot": "#0e1017",
            "frameCol": "#242938", "sillCol": "#2c3242",
            "deskTop": "#382b22", "deskBevel": "#4a392d",
            "deskFront": "#211913", "deskSeam": "#140f0b",
            "sunbeamOp": 0.0, "sunbeamCol": "transparent",
            "lampOp": 0.74, "screenGlowOp": 0.34,
            "textMain": "#f1f5f9", "textSub": "#94a3b8",
            "accent": "#f59e0b",
            "moodLabel": "LATE NIGHT BUILD",
        },
    }
    c = palettes[mood]
    badge = f"{time_str} · {c['moodLabel']} · INDONESIA"
    stack_str = " · ".join(langs[:4])
    stats_line = (
        f"{commits:,} CONTRIBUTIONS (YTD)  ·  STACK: {stack_str}"
        if commits > 0
        else f"STACK: {stack_str}  ·  BUILDING CLEAN SYSTEMS &amp; INTERFACES"
    )

    orb_svg = ""
    if c["orbR"] > 0:
        crescent = (
            f'<circle cx="{c["orbX"] + 6}" cy="{c["orbY"] - 3}" r="{c["orbR"] - 1}" fill="{c["skyTop"]}" />'
            if mood == "night"
            else ""
        )
        orb_svg = f"""
              <circle cx="{c['orbX']}" cy="{c['orbY']}" r="{c['orbR'] + 14}" fill="{c['orbColor']}" opacity="0.16" />
              <circle cx="{c['orbX']}" cy="{c['orbY']}" r="{c['orbR']}" fill="{c['orbColor']}" opacity="0.94" />
              {crescent}"""

    sky_extras = ""
    if mood == "night":
        sky_extras = """
              <circle cx="92" cy="60" r="1.5" fill="#fff" class="star-a"/>
              <circle cx="148" cy="82" r="1.2" fill="#fff" class="star-b"/>
              <circle cx="204" cy="54" r="1.8" fill="#fff" class="star-c"/>
              <circle cx="235" cy="96" r="1.1" fill="#fff" class="star-a"/>
              <circle cx="348" cy="72" r="1.5" fill="#fff" class="star-b"/>
              <circle cx="122" cy="112" r="1.1" fill="#fff" class="star-c"/>
              <circle cx="368" cy="108" r="1.3" fill="#fff" class="star-a"/>
              <line x1="335" y1="48" x2="365" y2="34" stroke="#f8fafc" stroke-width="1.4" stroke-linecap="round" class="shoot-star" />
              <g class="plane-fly" transform="translate(0, 92)">
                <circle cx="0" cy="0" r="1.8" fill="#ef4444" class="plane-blink" />
                <circle cx="5" cy="1" r="1.2" fill="#f8fafc" opacity="0.7" />
              </g>"""
    else:
        cloud_fill = "#94a3b8" if mood == "rain" else "#ffffff"
        cloud_fill2 = "#cbd5e1" if mood == "rain" else "#ffffff"
        c_op1 = "0.45" if mood == "rain" else "0.72"
        c_op2 = "0.35" if mood == "rain" else "0.48"
        sky_extras = f"""
              <g class="cloud-a" opacity="{c_op1}" fill="{cloud_fill}">
                <rect x="40" y="70" width="76" height="16" rx="8"/>
                <rect x="56" y="60" width="44" height="14" rx="7"/>
              </g>
              <g class="cloud-b" opacity="{c_op2}" fill="{cloud_fill2}">
                <rect x="40" y="112" width="58" height="12" rx="6"/>
              </g>"""
        if mood in ("morning", "sunset"):
            b1 = "#475569" if mood == "morning" else "#3b1d3e"
            b2 = "#64748b" if mood == "morning" else "#4c1d4c"
            sky_extras += f"""
              <g class="bird-a" stroke="{b1}" stroke-width="1.4" fill="none" stroke-linecap="round">
                <path d="M 60 98 Q 64 94 68 98 Q 72 94 76 98" />
                <path d="M 82 106 Q 85 103 88 106 Q 91 103 94 106" />
              </g>
              <g class="bird-b" stroke="{b2}" stroke-width="1.1" fill="none" stroke-linecap="round">
                <path d="M 55 72 Q 58 69 61 72 Q 64 69 67 72" />
              </g>"""

    city_lights_svg = ""
    if c["cityLights"]:
        city_lights_svg = """
              <g fill="#fde68a">
                <rect x="86" y="188" width="4" height="5" opacity="0.82"/><rect x="96" y="188" width="4" height="5" class="win-flicker-1"/>
                <rect x="162" y="182" width="4" height="5" opacity="0.82"/><rect x="172" y="192" width="4" height="5" class="win-flicker-2"/>
                <rect x="244" y="192" width="4" height="5" opacity="0.82"/><rect x="256" y="192" width="4" height="5" opacity="0.78"/>
                <rect x="326" y="184" width="4" height="5" class="win-flicker-2"/><rect x="338" y="184" width="4" height="5" opacity="0.82"/>
                <rect x="326" y="196" width="4" height="5" opacity="0.8"/>
              </g>"""

    rain_flash = '<rect x="46" y="34" width="356" height="202" fill="#e0f2fe" class="flash-rain" />' if mood == "rain" else ""
    rain_svg = build_rain_streaks() if mood == "rain" else ""

    sunbeam_svg = ""
    desk_sun_patch = ""
    if c["sunbeamOp"] > 0:
        sunbeam_svg = """
            <polygon points="46,34 402,34 548,292 120,292" fill="url(#sunBeam)" />
            <circle cx="195" cy="175" r="1.8" fill="#fef08a" class="dust-a" />
            <circle cx="290" cy="215" r="1.4" fill="#ffffff" class="dust-b" />
            <circle cx="360" cy="165" r="1.6" fill="#fef08a" class="dust-c" />"""
        desk_sun_patch = f'<polygon points="120,292 435,292 415,316 140,316" fill="{c["sunbeamCol"]}" opacity="{c["sunbeamOp"] * 0.55:.2f}" />'

    lamp_cone = (
        '<polygon points="18,38 -56,158 92,158" fill="url(#lampLight)" class="lamp-pulse" />'
        if c["lampOp"] > 0.05
        else ""
    )
    lamp_shade = "#f59e0b" if c["lampOp"] > 0.05 else "#d97706"
    outer_border = "#30363d" if is_dark else "#d8d3c8"

    return f"""<svg viewBox="0 0 880 392" width="880" height="392" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="AnasHarun Living Studio">
  <style>
    @keyframes steamRise {{
      0% {{ transform: translateY(0px) scaleX(1); opacity: 0; }}
      25% {{ opacity: 0.62; }}
      75% {{ opacity: 0.3; }}
      100% {{ transform: translateY(-28px) scaleX(1.24); opacity: 0; }}
    }}
    @keyframes cloudDriftSlow {{ 0% {{ transform: translateX(-85px); }} 100% {{ transform: translateX(425px); }} }}
    @keyframes cloudDriftFast {{ 0% {{ transform: translateX(-60px); }} 100% {{ transform: translateX(425px); }} }}
    @keyframes twinkle {{ 0%, 100% {{ opacity: 0.2; }} 50% {{ opacity: 1; }} }}
    @keyframes cityFlicker {{ 0%, 82%, 100% {{ opacity: 0.85; }} 86%, 94% {{ opacity: 0.15; }} }}
    @keyframes planeFly {{
      0% {{ transform: translate(395px, 6px); opacity: 0; }}
      8% {{ opacity: 0.9; }}
      92% {{ opacity: 0.9; }}
      100% {{ transform: translate(-45px, -14px); opacity: 0; }}
    }}
    @keyframes planeBlink {{ 0%, 55% {{ opacity: 1; }} 60%, 100% {{ opacity: 0.15; }} }}
    @keyframes shootingStar {{
      0%, 74% {{ transform: translate(0px, 0px); opacity: 0; }}
      78% {{ opacity: 0.95; }}
      90% {{ transform: translate(-115px, 52px); opacity: 0; }}
      100% {{ transform: translate(-115px, 52px); opacity: 0; }}
    }}
    @keyframes dustFloatA {{
      0%, 100% {{ transform: translate(0px, 0px); opacity: 0.15; }}
      50% {{ transform: translate(14px, -18px); opacity: 0.72; }}
    }}
    @keyframes dustFloatB {{
      0%, 100% {{ transform: translate(0px, 0px); opacity: 0.12; }}
      50% {{ transform: translate(-12px, -22px); opacity: 0.62; }}
    }}
    @keyframes distantFlash {{
      0%, 89%, 93%, 100% {{ opacity: 0; }}
      90.5% {{ opacity: 0.24; }}
      92% {{ opacity: 0.14; }}
    }}
    @keyframes curtainSway {{ 0%, 100% {{ transform: skewX(0deg); }} 50% {{ transform: skewX(2.2deg); }} }}
    @keyframes leafSway {{ 0%, 100% {{ transform: rotate(-1.8deg); }} 50% {{ transform: rotate(2.1deg); }} }}
    @keyframes catBreathe {{ 0%, 100% {{ transform: scaleY(1); }} 50% {{ transform: scaleY(1.055); }} }}
    @keyframes tailSwing {{ 0%, 100% {{ transform: rotate(-9deg); }} 50% {{ transform: rotate(12deg); }} }}
    @keyframes earTwitch {{ 0%, 84%, 100% {{ transform: rotate(0deg); }} 88% {{ transform: rotate(-10deg); }} 92% {{ transform: rotate(4deg); }} }}
    @keyframes eyeBlink {{ 0%, 89%, 100% {{ transform: scaleY(1); }} 93% {{ transform: scaleY(0.1); }} }}
    @keyframes rainFall {{
      0% {{ transform: translate(0px, -20px); opacity: 0; }}
      15% {{ opacity: 0.68; }}
      85% {{ opacity: 0.68; }}
      100% {{ transform: translate(-28px, 200px); opacity: 0; }}
    }}
    @keyframes glassDrop {{
      0% {{ transform: translateY(0px); opacity: 0; }}
      15% {{ opacity: 0.58; }}
      80% {{ opacity: 0.45; }}
      100% {{ transform: translateY(72px); opacity: 0; }}
    }}
    @keyframes birdGlide {{
      0% {{ transform: translateX(-35px) translateY(0px); opacity: 0; }}
      10% {{ opacity: 0.72; }}
      50% {{ transform: translateX(185px) translateY(-13px); opacity: 0.75; }}
      90% {{ opacity: 0.58; }}
      100% {{ transform: translateX(390px) translateY(-4px); opacity: 0; }}
    }}
    @keyframes webScroll {{
      0%, 15% {{ transform: translateY(0px); }}
      48%, 64% {{ transform: translateY(-30px); }}
      100% {{ transform: translateY(0px); }}
    }}
    @keyframes scrollThumb {{
      0%, 15% {{ transform: translateY(0px); }}
      48%, 64% {{ transform: translateY(25px); }}
      100% {{ transform: translateY(0px); }}
    }}
    @keyframes miniCursor {{
      0%, 100% {{ transform: translate(0px, 0px); }}
      30% {{ transform: translate(62px, 8px); }}
      65% {{ transform: translate(34px, 34px); }}
    }}
    @keyframes chartDraw {{
      0%, 20% {{ stroke-dashoffset: 65; }}
      55%, 85% {{ stroke-dashoffset: 0; }}
      100% {{ stroke-dashoffset: 65; }}
    }}
    @keyframes secondTick {{ from {{ transform: rotate(0deg); }} to {{ transform: rotate(360deg); }} }}
    @keyframes lampGlowPulse {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.87; }} }}

    .steam-1 {{ animation: steamRise 3.4s ease-in-out infinite; }}
    .steam-2 {{ animation: steamRise 3.4s ease-in-out 1.1s infinite; }}
    .steam-3 {{ animation: steamRise 3.4s ease-in-out 2.2s infinite; }}
    .cloud-a {{ animation: cloudDriftSlow 34s linear infinite; }}
    .cloud-b {{ animation: cloudDriftFast 23s linear -11s infinite; }}
    .star-a {{ animation: twinkle 3.1s ease-in-out infinite; }}
    .star-b {{ animation: twinkle 4.3s ease-in-out 1.1s infinite; }}
    .star-c {{ animation: twinkle 2.7s ease-in-out 0.6s infinite; }}
    .win-flicker-1 {{ animation: cityFlicker 9s steps(1) infinite; }}
    .win-flicker-2 {{ animation: cityFlicker 13s steps(1) 3s infinite; }}
    .plane-fly {{ animation: planeFly 22s linear infinite; }}
    .plane-blink {{ animation: planeBlink 1.1s steps(1) infinite; }}
    .shoot-star {{ animation: shootingStar 7.8s ease-in infinite; }}
    .dust-a {{ animation: dustFloatA 6.2s ease-in-out infinite; }}
    .dust-b {{ animation: dustFloatB 7.8s ease-in-out 1.8s infinite; }}
    .dust-c {{ animation: dustFloatA 5.4s ease-in-out 3.1s infinite; }}
    .flash-rain {{ animation: distantFlash 11s ease-in-out infinite; }}
    .curtain-sway {{ animation: curtainSway 6.5s ease-in-out infinite; transform-box: fill-box; transform-origin: top left; }}
    .leaf-sway {{ animation: leafSway 5.2s ease-in-out infinite; transform-box: fill-box; transform-origin: bottom center; }}
    .vine-sway {{ animation: leafSway 6.8s ease-in-out infinite; transform-box: fill-box; transform-origin: top center; }}
    .bird-a {{ animation: birdGlide 18s linear infinite; }}
    .bird-b {{ animation: birdGlide 24s linear -10s infinite; }}
    .cat-breathe {{ animation: catBreathe 4.2s ease-in-out infinite; transform-box: fill-box; transform-origin: bottom center; }}
    .tail-swing {{ animation: tailSwing 3.2s ease-in-out infinite; transform-box: fill-box; transform-origin: left center; }}
    .ear-twitch {{ animation: earTwitch 5.1s ease-in-out infinite; transform-box: fill-box; transform-origin: bottom center; }}
    .eye-blink {{ animation: eyeBlink 4.5s ease-in-out infinite; transform-box: fill-box; transform-origin: center; }}
    .web-scroll {{ animation: webScroll 7.8s ease-in-out infinite; }}
    .scroll-thumb {{ animation: scrollThumb 7.8s ease-in-out infinite; }}
    .mini-cursor {{ animation: miniCursor 7.8s ease-in-out infinite; }}
    .chart-draw {{ stroke-dasharray: 65; animation: chartDraw 7.8s ease-in-out infinite; }}
    .second-hand {{ animation: secondTick 60s linear infinite; transform-origin: 0px 0px; }}
    .lamp-pulse {{ animation: lampGlowPulse 4.2s ease-in-out infinite; }}
    .glass-drop-1 {{ animation: glassDrop 4.2s ease-in infinite; }}
    .glass-drop-2 {{ animation: glassDrop 5.4s ease-in 1.9s infinite; }}
  </style>

  <defs>
    <clipPath id="outerClip"><rect x="0.5" y="0.5" width="879" height="391" rx="14"/></clipPath>
    <linearGradient id="wallG" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{c['wallTop']}"/><stop offset="100%" stop-color="{c['wallBot']}"/>
    </linearGradient>
    <linearGradient id="skyG" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{c['skyTop']}"/><stop offset="55%" stop-color="{c['skyMid']}"/><stop offset="100%" stop-color="{c['skyBot']}"/>
    </linearGradient>
    <linearGradient id="lampLight" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#fde68a" stop-opacity="{c['lampOp']}"/>
      <stop offset="65%" stop-color="#fbbf24" stop-opacity="{c['lampOp'] * 0.26:.2f}"/>
      <stop offset="100%" stop-color="#fbbf24" stop-opacity="0"/>
    </linearGradient>
    <radialGradient id="screenGlow" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#38bdf8" stop-opacity="{c['screenGlowOp']}"/><stop offset="100%" stop-color="#38bdf8" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="screenGlass" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0.11"/><stop offset="45%" stop-color="#ffffff" stop-opacity="0"/><stop offset="100%" stop-color="#ffffff" stop-opacity="0.03"/>
    </linearGradient>
    <linearGradient id="sunBeam" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{c['sunbeamCol']}" stop-opacity="{c['sunbeamOp']}"/><stop offset="100%" stop-color="{c['sunbeamCol']}" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="webHeroGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#c26d4a"/><stop offset="100%" stop-color="#8c3b19"/>
    </linearGradient>
    <clipPath id="winArea"><rect x="46" y="34" width="356" height="202" rx="4"/></clipPath>
    <clipPath id="monScreenClip"><rect x="17" y="17" width="190" height="82" rx="2"/></clipPath>
  </defs>

  <g clip-path="url(#outerClip)">
    <!-- Studio Wall -->
    <rect width="880" height="392" fill="url(#wallG)" />
    <line x1="0" y1="292" x2="880" y2="292" stroke="{c['frameCol']}" stroke-width="1" opacity="0.65" />

    <!-- Left Studio Window -->
    <rect x="40" y="29" width="376" height="222" rx="7" fill="#000000" opacity="{'0.22' if mood == 'night' else '0.06'}" />
    <rect x="36" y="24" width="376" height="222" rx="7" fill="{c['frameCol']}" />

    <g clip-path="url(#winArea)">
      <rect x="46" y="34" width="356" height="202" fill="url(#skyG)" />
      {rain_flash}
      {orb_svg}
      {sky_extras}
      <path d="M 46 236 L 46 184 L 118 156 L 192 178 L 274 148 L 352 174 L 402 158 L 402 236 Z" fill="{c['mtFar']}" opacity="0.72" />
      <path d="M 46 236 L 46 196 L 78 196 L 78 180 L 112 180 L 112 204 L 154 204 L 154 174 L 188 174 L 188 198 L 236 198 L 236 184 L 272 184 L 272 206 L 316 206 L 316 176 L 358 176 L 358 196 L 402 196 L 402 236 Z" fill="{c['cityCol']}" />
      <path d="M 46 236 Q 74 212 106 226 Q 134 210 162 236 M 286 236 Q 318 214 354 224 Q 378 212 402 236 Z" fill="{c['treeCol']}" opacity="0.65" />
      {city_lights_svg}
      {rain_svg}
      <polygon points="105,34 152,34 78,236 46,236" fill="#ffffff" opacity="{'0.03' if mood == 'night' else '0.09'}" />
      <polygon points="295,34 316,34 242,236 221,236" fill="#ffffff" opacity="{'0.025' if mood == 'night' else '0.06'}" />
      <g class="curtain-sway">
        <path d="M 46 34 L 106 34 Q 88 125 94 236 L 46 236 Z" fill="#ffffff" opacity="{'0.08' if mood == 'night' else '0.24'}" />
        <path d="M 46 34 L 78 34 Q 68 125 72 236 L 46 236 Z" fill="#ffffff" opacity="{'0.06' if mood == 'night' else '0.18'}" />
      </g>
    </g>

    <line x1="224" y1="34" x2="224" y2="236" stroke="{c['frameCol']}" stroke-width="6" />
    <line x1="46" y1="164" x2="402" y2="164" stroke="{c['frameCol']}" stroke-width="5" />
    <rect x="28" y="238" width="392" height="12" rx="3" fill="{c['sillCol']}" />
    <rect x="34" y="250" width="380" height="5" fill="#000000" opacity="0.09" />

    {sunbeam_svg}

    <!-- Editorial Greeting -->
    <text x="448" y="46" fill="{c['accent']}" font-size="10.5" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" letter-spacing="1.4">● {badge}</text>
    <text x="448" y="81" fill="{c['textMain']}" font-size="27" font-weight="700" font-family="Georgia, 'Times New Roman', serif">Halo, saya {DISPLAY_NAME}.</text>
    <text x="448" y="105" fill="{c['textSub']}" font-size="13" font-family="system-ui, -apple-system, sans-serif">Full-Stack Engineer, AI/ML Builder &amp; UI Craftsman.</text>

    <!-- Live Sweeping Analog Wall Clock -->
    <g transform="translate(824, 68)">
      <circle cx="2" cy="3" r="22" fill="#000000" opacity="0.07" />
      <circle cx="0" cy="0" r="22" fill="{c['wallTop']}" stroke="{c['frameCol']}" stroke-width="2" />
      <circle cx="0" cy="-16" r="1.2" fill="{c['textSub']}" /><circle cx="16" cy="0" r="1.2" fill="{c['textSub']}" />
      <circle cx="0" cy="16" r="1.2" fill="{c['textSub']}" /><circle cx="-16" cy="0" r="1.2" fill="{c['textSub']}" />
      <line x1="0" y1="0" x2="0" y2="-9.5" stroke="{c['textMain']}" stroke-width="2" stroke-linecap="round" transform="rotate({hour_deg:.1f})" />
      <line x1="0" y1="0" x2="0" y2="-14.5" stroke="{c['textSub']}" stroke-width="1.5" stroke-linecap="round" transform="rotate({min_deg:.1f})" />
      <line x1="0" y1="3" x2="0" y2="-16.5" stroke="{c['accent']}" stroke-width="1" stroke-linecap="round" class="second-hand" />
      <circle cx="0" cy="0" r="2.1" fill="{c['accent']}" />
    </g>

    <!-- Floating Wall Shelf -->
    <g transform="translate(448, 122)">
      <rect x="4" y="38" width="166" height="4" rx="2" fill="#000000" opacity="0.08" />
      <rect x="14" y="8" width="8" height="24" rx="1.5" fill="#c26d4a" />
      <rect x="24" y="11" width="7" height="21" rx="1.5" fill="#3f6212" />
      <rect x="33" y="6" width="9" height="26" rx="1.5" fill="#d97706" />
      <rect x="44" y="13" width="7" height="19" rx="1.5" fill="#64748b" />
      <rect x="68" y="4" width="32" height="28" rx="2" fill="{c['sillCol']}" stroke="{c['frameCol']}" stroke-width="1.4" />
      <circle cx="84" cy="18" r="6.5" fill="{c['accent']}" opacity="0.72" />
      <rect x="118" y="14" width="20" height="18" rx="3" fill="#d6d3d1" />
      <g class="vine-sway">
        <path d="M 128 16 Q 140 28 135 42" fill="none" stroke="#2f855a" stroke-width="1.7" />
        <ellipse cx="137" cy="31" rx="4.5" ry="2.6" fill="#38a169" transform="rotate(24 137 31)" />
        <ellipse cx="132" cy="40" rx="4" ry="2.4" fill="#2f855a" transform="rotate(-18 132 40)" />
      </g>
      <rect x="0" y="32" width="166" height="6" rx="2" fill="{c['deskTop']}" />
    </g>

    <!-- Wooden Studio Desk + Recessed Drawers -->
    <rect x="0" y="292" width="880" height="24" fill="{c['deskTop']}" />
    <rect x="0" y="292" width="880" height="2.5" fill="{c['deskBevel']}" opacity="0.85" />
    <g stroke="{c['deskFront']}" stroke-width="0.9" opacity="0.22">
      <line x1="40" y1="301" x2="210" y2="301" /><line x1="290" y1="308" x2="430" y2="308" />
      <line x1="680" y1="302" x2="840" y2="302" />
    </g>
    {desk_sun_patch}

    <rect x="0" y="316" width="880" height="76" fill="{c['deskFront']}" />
    <rect x="0" y="316" width="880" height="3" fill="#000000" opacity="0.16" />
    <rect x="22" y="328" width="600" height="50" rx="4" fill="none" stroke="{c['deskSeam']}" stroke-width="1.2" opacity="0.6" />
    <rect x="638" y="328" width="220" height="50" rx="4" fill="none" stroke="{c['deskSeam']}" stroke-width="1.2" opacity="0.6" />
    <rect x="726" y="350" width="44" height="5" rx="2.5" fill="#d97706" opacity="0.72" />

    <!-- Felt Desk Mat + Sketchbook -->
    <rect x="434" y="300" width="248" height="9" rx="3" fill="#1e293b" opacity="0.48" />
    <g transform="translate(334, 286)">
      <ellipse cx="30" cy="11" rx="30" ry="3.5" fill="#000000" opacity="0.15" />
      <path d="M 2 9 L 28 7 L 28 11 L 2 11 Z" fill="#f5f2eb" stroke="#d6d3d1" stroke-width="0.8" />
      <path d="M 28 7 L 56 9 L 56 11 L 28 11 Z" fill="#faf8f3" stroke="#d6d3d1" stroke-width="0.8" />
      <line x1="60" y1="10" x2="78" y2="9" stroke="#27272a" stroke-width="2" stroke-linecap="round" />
    </g>

    <!-- Studio Monitor: Living Web Showcase -->
    <ellipse cx="556" cy="236" rx="122" ry="56" fill="url(#screenGlow)" />
    <g transform="translate(446, 174)">
      <rect x="4" y="122" width="216" height="4" rx="2" fill="#000000" opacity="0.18" />
      <rect x="12" y="0" width="200" height="106" rx="7" fill="#18181b" stroke="#3f3f46" stroke-width="1.8" />
      <rect x="17" y="5" width="190" height="12" rx="2" fill="#ece8df" />
      <circle cx="23.5" cy="11" r="1.8" fill="#ef4444" /><circle cx="29" cy="11" r="1.8" fill="#f59e0b" /><circle cx="34.5" cy="11" r="1.8" fill="#22c55e" />
      <rect x="58" y="7.5" width="104" height="7" rx="3.5" fill="#ffffff" />
      <text x="86" y="12.8" fill="#78716c" font-size="4.8" font-family="ui-monospace, monospace">anasharun.dev</text>

      <g clip-path="url(#monScreenClip)">
        <rect x="17" y="17" width="190" height="82" fill="#f6f4ee" />
        <g class="web-scroll">
          <text x="25" y="26" fill="#1c1917" font-size="5.4" font-weight="700" font-family="Georgia, serif">ANASHARUN</text>
          <g fill="#78716c">
            <rect x="144" y="23" width="14" height="2" rx="1" /><rect x="162" y="23" width="14" height="2" rx="1" /><rect x="180" y="23" width="14" height="2" rx="1" />
          </g>
          <rect x="25" y="31" width="100" height="41" rx="4" fill="url(#webHeroGrad)" />
          <text x="31" y="45" fill="#ffffff" font-size="7.4" font-weight="700" font-family="Georgia, serif">Crafting Digital</text>
          <text x="31" y="54" fill="#ffffff" font-size="7.4" font-weight="700" font-family="Georgia, serif">Experiences.</text>
          <rect x="31" y="61" width="32" height="5.5" rx="2.75" fill="#ffffff" opacity="0.92" />
          <circle cx="107" cy="48" r="11" fill="#fde68a" opacity="0.38" />
          <circle cx="113" cy="55" r="6.5" fill="#ffffff" opacity="0.24" />

          <rect x="130" y="31" width="64" height="41" rx="4" fill="#1c1917" />
          <circle cx="162" cy="48" r="10" fill="none" stroke="#f59e0b" stroke-width="1.6" />
          <circle cx="162" cy="48" r="4" fill="#fb923c" class="lamp-pulse" />
          <rect x="139" y="64" width="32" height="2.4" rx="1" fill="#a8a29e" />

          <rect x="25" y="77" width="53" height="34" rx="3.5" fill="#e7e0d2" />
          <circle cx="51.5" cy="92" r="8" fill="#c26d4a" opacity="0.88" />
          <rect x="83" y="77" width="53" height="34" rx="3.5" fill="#dce8e0" />
          <rect x="93" y="86" width="33" height="15" rx="2" fill="#2f855a" opacity="0.82" />
          <rect x="141" y="77" width="53" height="34" rx="3.5" fill="#e2e8f0" />
          <path d="M 148 100 L 161 87 L 173 95 L 187 84" fill="none" stroke="#0284c7" stroke-width="2" stroke-linecap="round" class="chart-draw" />
        </g>
        <g class="mini-cursor" transform="translate(76, 48)">
          <polygon points="0,0 0,8 2.4,6 5,9 6.2,7.8 3.6,5 6.4,5" fill="#18181b" stroke="#ffffff" stroke-width="0.7" />
        </g>
        <rect x="202" y="20" width="2.5" height="24" rx="1.25" fill="#a8a29e" opacity="0.65" class="scroll-thumb" />
      </g>
      <rect x="17" y="5" width="190" height="94" rx="3" fill="url(#screenGlass)" />
      <rect x="103" y="106" width="18" height="10" fill="#52525b" />
      <rect x="94" y="114" width="36" height="3" rx="1" fill="#71717a" />
      <rect x="0" y="116" width="224" height="6" rx="2" fill="{c['deskTop']}" stroke="#000000" stroke-opacity="0.18" />
    </g>

    <!-- Keyboard + Mouse -->
    <rect x="506" y="301" width="96" height="6" rx="2" fill="#334155" />
    <rect x="616" y="302" width="18" height="5" rx="2.5" fill="#475569" />

    <!-- Articulated Architect Lamp -->
    <g transform="translate(744, 158)">
      {lamp_cone}
      <path d="M 74 139 Q 94 140 104 134" fill="none" stroke="#27272a" stroke-width="1.6" opacity="0.65" />
      <ellipse cx="56" cy="142" rx="24" ry="3.5" fill="#000000" opacity="0.18" />
      <line x1="56" y1="138" x2="66" y2="86" stroke="#52525b" stroke-width="4" stroke-linecap="round"/>
      <line x1="66" y1="86" x2="24" y2="38" stroke="#52525b" stroke-width="3.5" stroke-linecap="round"/>
      <circle cx="66" cy="86" r="4.5" fill="#71717a" />
      <path d="M 2 42 Q 18 16 36 42 Z" fill="{lamp_shade}" />
      <rect x="34" y="134" width="44" height="7" rx="3.5" fill="#3f3f46" />
    </g>

    <!-- Ceramic Coffee Mug + Rising Steam -->
    <g transform="translate(686, 266)">
      <ellipse cx="17" cy="32" rx="18" ry="3.2" fill="#000000" opacity="0.16" />
      <path d="M 9 -4 Q 5 -13 11 -20" fill="none" stroke="{c['textSub']}" stroke-width="1.5" stroke-linecap="round" class="steam-1" />
      <path d="M 17 -4 Q 21 -14 15 -22" fill="none" stroke="{c['textSub']}" stroke-width="1.4" stroke-linecap="round" class="steam-2" />
      <path d="M 24 -4 Q 20 -11 25 -18" fill="none" stroke="{c['textSub']}" stroke-width="1.3" stroke-linecap="round" class="steam-3" />
      <rect x="0" y="28" width="34" height="3.5" rx="1.5" fill="#92400e" opacity="0.65" />
      <rect x="4" y="0" width="26" height="28" rx="4" fill="#f5f5f4" stroke="#d6d3d1" />
      <path d="M 30 6 C 39 6, 39 20, 30 20" fill="none" stroke="#e7e5e4" stroke-width="3" />
    </g>

    <!-- Potted Monstera -->
    <g transform="translate(68, 230)">
      <ellipse cx="28" cy="70" rx="22" ry="4" fill="#000000" opacity="0.18" />
      <g class="leaf-sway">
        <path d="M 26 42 Q 6 14 0 22 Q 10 38 26 44" fill="#2f855a" />
        <path d="M 28 42 Q 28 4 18 0 Q 16 24 26 44" fill="#38a169" />
        <path d="M 28 42 Q 52 14 58 24 Q 44 38 28 44" fill="#276749" />
        <path d="M 26 42 Q 18 16 34 10 Q 36 28 28 44" fill="#48bb78" opacity="0.7" />
      </g>
      <polygon points="10,42 46,42 40,70 16,70" fill="#c26d4a" />
      <rect x="8" y="38" width="40" height="6" rx="2" fill="#d17b58" />
    </g>

    <!-- Living Ragdoll Cat on Woven Mat -->
    <g transform="translate(206, 256)">
      <ellipse cx="36" cy="41.5" rx="38" ry="6.5" fill="#000000" opacity="0.14" />
      <ellipse cx="36" cy="40.5" rx="36" ry="5.5" fill="#e7dfd1" stroke="#c26d4a" stroke-width="1" stroke-dasharray="3 2" />
      <g class="cat-breathe">
        <path d="M 55 34 C 69 34, 73 24, 63 20" fill="none" stroke="#f5f0e6" stroke-width="6.5" stroke-linecap="round" class="tail-swing" />
        <path d="M 66 25 Q 67 21 63 20" fill="none" stroke="#8b735b" stroke-width="6.5" stroke-linecap="round" class="tail-swing" />
        <path d="M 7 40 C 5 21, 19 14, 35 14 C 50 14, 59 23, 57 40 Z" fill="#f5f0e6" />
        <ellipse cx="16" cy="40" rx="6.5" ry="3.2" fill="#e7dfd1" />
        <ellipse cx="30" cy="40" rx="6.5" ry="3.2" fill="#e7dfd1" />
        <circle cx="21" cy="19" r="12.5" fill="#faf7f0" />
        <ellipse cx="21" cy="21" rx="7" ry="4.8" fill="#a89078" opacity="0.55" />
        <g class="ear-twitch">
          <polygon points="10,12 10,0 19,8" fill="#8b735b" />
        </g>
        <polygon points="23,8 32,0 32,12" fill="#8b735b" />
        <g class="eye-blink">
          <circle cx="16.5" cy="18.5" r="2.4" fill="#38bdf8" />
          <circle cx="25.5" cy="18.5" r="2.4" fill="#38bdf8" />
          <circle cx="16.5" cy="18.5" r="1.1" fill="#0f172a" />
          <circle cx="25.5" cy="18.5" r="1.1" fill="#0f172a" />
          <circle cx="15.9" cy="17.8" r="0.6" fill="#ffffff" />
          <circle cx="24.9" cy="17.8" r="0.6" fill="#ffffff" />
        </g>
        <circle cx="21" cy="21.8" r="1.3" fill="#785a46" />
        <g stroke="#a89078" stroke-width="0.65" opacity="0.75">
          <line x1="12" y1="21" x2="5" y2="20" /><line x1="12" y1="23" x2="6" y2="24" />
          <line x1="30" y1="21" x2="37" y2="20" /><line x1="30" y1="23" x2="36" y2="24" />
        </g>
      </g>
    </g>

    <!-- Live Engraved Stats Inside Left Desk Drawer -->
    <text x="40" y="357" fill="#ffffff" opacity="0.8" font-size="11" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" letter-spacing="1.2">{stats_line}</text>
  </g>

  <!-- Crisp Outer Border -->
  <rect x="0.5" y="0.5" width="879" height="391" rx="14" fill="none" stroke="{outer_border}" stroke-width="1" />
</svg>
"""


def main() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    commits, langs = fetch_github_stats()
    mood, time_str, hour_deg, min_deg = get_wib_context()

    light_svg = render_svg(False, mood, time_str, hour_deg, min_deg, commits, langs)
    dark_svg = render_svg(True, mood, time_str, hour_deg, min_deg, commits, langs)

    (ASSETS_DIR / "studio-light.svg").write_text(light_svg, encoding="utf-8")
    (ASSETS_DIR / "studio-dark.svg").write_text(dark_svg, encoding="utf-8")

    print(f"Generated studio SVGs for {USERNAME} | mood={mood} | time={time_str} | commits={commits} | langs={langs}")


if __name__ == "__main__":
    main()
