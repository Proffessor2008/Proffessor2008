import base64
import html
import os
import sys
import time
from datetime import datetime

import requests

USERNAME = "kot-yshlepan"
DOT = chr(46)
SCHEME = "https" + chr(58) + "//"
API_BASE = SCHEME + "api" + DOT + "chess" + DOT + "com/pub/player/"
SVG_NS = "http" + chr(58) + "//www" + DOT + "w3" + DOT + "org/2000/svg"
PROFILE_LABEL = "chess" + DOT + "com/member/" + USERNAME

# Chess.com просит указывать User-Agent с контактом. Если сервис режет один вариант,
# пробуем следующий. Впиши свой e-mail в CONTACT — так запрос выглядит «легитимнее».
CONTACT = "Proffessor2008@users.noreply.github.com"
HEADER_VARIANTS = [
    {
        "User-Agent": f"ChessProfileBadge/1.0 (username: {USERNAME}; contact: {CONTACT})",
        "Accept": "application/json",
    },
    {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
            f"Chrome/124.0 Safari/537.36 ChessProfileBadge/1.0 ({CONTACT})"
        ),
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
    },
]
HEADERS = HEADER_VARIANTS[0]

W, H = 830, 332
FONT = "Segoe UI, Roboto, Helvetica, Arial, sans-serif"

GREEN = "#81b64c"
GREEN_DARK = "#5d8a33"
GOLD = "#ffd35c"
LOSS = "#e0564f"
DRAW = "#8b8987"
BG = "#211f1c"

MODES = [
    ("chess_rapid", "Рапид", "rapid"),
    ("chess_blitz", "Блиц", "blitz"),
    ("chess_bullet", "Пуля", "bullet"),
    ("chess_daily", "Дневные", "daily"),
]


# ---------------------------------------------------------------- network ---

def fetch_json(url, attempts=3):
    """Перебираем варианты заголовков и делаем повторы с паузой."""
    last_status = None
    for attempt in range(attempts):
        for headers in HEADER_VARIANTS:
            try:
                resp = requests.get(url, headers=headers, timeout=15)
            except requests.RequestException as e:
                print(f"Request error: {e}")
                continue
            last_status = resp.status_code
            if resp.status_code == 200 and resp.text.strip():
                return resp.json()
            print(f"HTTP {resp.status_code} for {url} (UA: {headers['User-Agent'][:40]}...)")
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"Chess.com API error: HTTP {last_status} for {url}")


def download_data_uri(url):
    if not url:
        return ""
    try:
        r = None
        for headers in HEADER_VARIANTS:
            r = requests.get(url, headers=headers, timeout=20)
            if r.status_code == 200 and r.content:
                break
        if r is not None and r.status_code == 200 and r.content:
            low = url.lower()
            mime = "image/png" if ".png" in low else "image/webp" if ".webp" in low else "image/jpeg"
            print(f"Loaded avatar: {url} ({len(r.content)} bytes)")
            return f"data:{mime};base64," + base64.b64encode(r.content).decode("utf-8")
    except Exception as e:
        print(f"Failed {url}: {e}")
    return ""


# ------------------------------------------------------------------- data ---

def fmt_date(ts):
    return datetime.fromtimestamp(ts).strftime("%d.%m.%Y") if ts else ""


def get_chess_data():
    profile = fetch_json(API_BASE + USERNAME)
    stats = fetch_json(API_BASE + USERNAME + "/stats")

    modes = []
    for key, label, icon in MODES:
        s = stats.get(key)
        if not s:
            modes.append({"label": label, "icon": icon, "rating": None})
            continue
        rec = s.get("record", {})
        modes.append({
            "label": label,
            "icon": icon,
            "rating": s.get("last", {}).get("rating"),
            "best": s.get("best", {}).get("rating"),
            "win": rec.get("win", 0),
            "draw": rec.get("draw", 0),
            "loss": rec.get("loss", 0),
        })

    total_games = sum(m.get("win", 0) + m.get("draw", 0) + m.get("loss", 0) for m in modes if m["rating"])
    total_wins = sum(m.get("win", 0) for m in modes if m["rating"])
    win_rate = round(total_wins * 100 / total_games) if total_games else None

    rated = [m for m in modes if m["rating"]]
    main = max(rated, key=lambda m: m["rating"]) if rated else None

    country_url = profile.get("country", "")
    country = country_url.rsplit("/", 1)[-1] if country_url else ""

    return {
        "name": html.escape(profile.get("username", USERNAME)),
        "title": html.escape(profile.get("title", "") or ""),
        "country": html.escape(country),
        "followers": profile.get("followers", 0),
        "joined": fmt_date(profile.get("joined")),
        "last_online": fmt_date(profile.get("last_online")),
        "avatar_uri": download_data_uri(profile.get("avatar")),
        "modes": modes,
        "main": main,
        "total_games": total_games,
        "win_rate": win_rate,
        "tactics": stats.get("tactics", {}).get("highest", {}).get("rating"),
        "rush": stats.get("puzzle_rush", {}).get("best", {}).get("score"),
    }


# -------------------------------------------------------------------- svg ---

def txt(x, y, content, size=12, fill="#c3c2c0", weight="normal", anchor="start"):
    return (
        f'<text x="{x}" y="{y}" fill="{fill}" font-family="{FONT}" font-size="{size}" '
        f'font-weight="{weight}" text-anchor="{anchor}">{content}</text>'
    )


def pawn(x, y, scale, fill=GREEN):
    return f'''<g transform="translate({x} {y}) scale({scale})" fill="{fill}">
    <circle cx="20" cy="10" r="7.5"/>
    <rect x="12" y="17" width="16" height="4.5" rx="2.2"/>
    <path d="M15.5 21.5 Q15 30 10 34 H30 Q25 30 24.5 21.5 Z"/>
    <rect x="7.5" y="34" width="25" height="5.5" rx="2.7"/>
  </g>'''


def mode_icon(kind, x, y, color):
    """Иконки 18x18, нарисованные примитивами — не зависят от шрифтов."""
    if kind == "rapid":  # часы
        return (f'<g transform="translate({x} {y})" stroke="{color}" stroke-width="1.8" fill="none" stroke-linecap="round">'
                f'<circle cx="9" cy="9" r="7.5"/><path d="M9 4.5 V9 L12 11"/></g>')
    if kind == "blitz":  # молния
        return (f'<g transform="translate({x} {y})"><path d="M10.5 0.5 L3 10 H8.5 L7 17.5 L15 7.5 H9.5 Z" fill="{color}"/></g>')
    if kind == "bullet":  # пуля
        return (f'<g transform="translate({x} {y})" fill="{color}"><path d="M3 5 H10 Q16.5 5 16.5 9 Q16.5 13 10 13 H3 Z"/>'
                f'<rect x="0" y="5" width="2.2" height="8" rx="1"/></g>')
    # daily — солнце
    rays = "".join(
        f'<path d="M9 0.8 V3" transform="rotate({a} 9 9)"/>' for a in range(0, 360, 45)
    )
    return (f'<g transform="translate({x} {y})" stroke="{color}" stroke-width="1.6" stroke-linecap="round" fill="none">'
            f'<circle cx="9" cy="9" r="3.6"/>{rays}</g>')


def board_layer():
    cells = []
    size = 32
    x0 = 430
    for i in range(0, (W - x0) // size + 1):
        for j in range(0, H // size + 1):
            if (i + j) % 2 == 0:
                cells.append(f'<rect x="{x0 + i * size}" y="{j * size}" width="{size}" height="{size}"/>')
    return (
        '<g fill="#ffffff" fill-opacity="0.045" clip-path="url(#cardClip)">' + "".join(cells) + "</g>"
        f'<rect x="{x0}" y="0" width="{W - x0}" height="{H}" fill="url(#boardFade)" clip-path="url(#cardClip)"/>'
    )


def build_cards(data):
    gap = 12
    left = 28
    card_w = (W - 2 * left - gap * 3) / 4
    y = 142
    out = []
    for i, m in enumerate(data["modes"]):
        x = left + i * (card_w + gap)
        is_main = data["main"] is not None and m is data["main"]
        stroke = GREEN if is_main else "#ffffff"
        s_op = "0.75" if is_main else "0.10"
        out.append(
            f'<rect x="{x:.1f}" y="{y}" width="{card_w:.1f}" height="112" rx="12" fill="#ffffff" fill-opacity="0.05" '
            f'stroke="{stroke}" stroke-opacity="{s_op}" stroke-width="1.4"/>'
        )
        out.append(mode_icon(m["icon"], f"{x + 14:.1f}", y + 12, GREEN if is_main else "#9a9895"))
        out.append(txt(f"{x + 38:.1f}", y + 26, m["label"], size=13, fill="#ffffff", weight="600"))

        if not m["rating"]:
            out.append(txt(f"{x + 14:.1f}", y + 68, "—", size=30, fill="#6b6966", weight="bold"))
            out.append(txt(f"{x + 14:.1f}", y + 90, "Пока нет партий", size=11, fill="#8b8987"))
            continue

        out.append(txt(f"{x + 14:.1f}", y + 64, m["rating"], size=32, fill=GREEN if is_main else "#ffffff", weight="bold"))
        out.append(txt(f"{x + card_w - 14:.1f}", y + 62, f"рекорд {m['best']}", size=11, fill=GOLD, anchor="end"))

        total = m["win"] + m["draw"] + m["loss"] or 1
        bx, bw, by = x + 14, card_w - 28, y + 76
        out.append(f'<rect x="{bx:.1f}" y="{by}" width="{bw:.1f}" height="7" rx="3.5" fill="#ffffff" fill-opacity="0.08"/>')
        cursor = bx
        for count, color in ((m["win"], GREEN), (m["draw"], DRAW), (m["loss"], LOSS)):
            seg = bw * count / total
            if seg > 0:
                out.append(f'<rect x="{cursor:.1f}" y="{by}" width="{seg:.1f}" height="7" fill="{color}" clip-path="url(#bar{i})"/>')
                cursor += seg
        out.append(
            f'<clipPath id="bar{i}"><rect x="{bx:.1f}" y="{by}" width="{bw:.1f}" height="7" rx="3.5"/></clipPath>'
        )
        out.append(
            txt(f"{x + 14:.1f}", y + 102,
                f'<tspan fill="{GREEN}" font-weight="bold">{m["win"]}В</tspan>  '
                f'<tspan fill="#a3a2a0" font-weight="bold">{m["draw"]}Н</tspan>  '
                f'<tspan fill="{LOSS}" font-weight="bold">{m["loss"]}П</tspan>',
                size=11)
        )
    return "\n  ".join(out)


def build_strip(data):
    def v(x, suffix=""):
        return "—" if x is None else f"{x}{suffix}"

    items = [
        ("Задачи, рекорд", v(data["tactics"]), "#6fb7ff"),
        ("Puzzle Rush", v(data["rush"]), "#c28cff"),
        ("Партий сыграно", v(data["total_games"]), "#ffffff"),
        ("Процент побед", v(data["win_rate"], "%"), GREEN),
        ("Подписчиков", v(data["followers"]), GOLD),
    ]
    gap = 12
    left = 28
    w = (W - 2 * left - gap * (len(items) - 1)) / len(items)
    y = 268
    out = []
    for i, (label, value, color) in enumerate(items):
        x = left + i * (w + gap)
        out.append(f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="44" rx="10" fill="#000000" fill-opacity="0.22"/>')
        out.append(f'<rect x="{x:.1f}" y="{y + 10}" width="3" height="24" rx="1.5" fill="{color}"/>')
        out.append(txt(f"{x + 16:.1f}", y + 19, label, size=10.5, fill="#9a9895"))
        out.append(txt(f"{x + 16:.1f}", y + 37, value, size=17, fill=color, weight="bold"))
    return "\n  ".join(out)


def build_svg(data):
    # аватар
    if data["avatar_uri"]:
        avatar = (f'<image x="28" y="28" width="84" height="84" href="{data["avatar_uri"]}" '
                  f'preserveAspectRatio="xMidYMid slice" clip-path="url(#avatarClip)"/>')
    else:
        avatar = f'<rect x="28" y="28" width="84" height="84" rx="14" fill="#312e2b"/>' + pawn(50, 46, 0.9)

    # звание (GM, IM ...) рядом с ником
    title_pill = ""
    if data["title"]:
        tx = 132 + len(data["name"]) * 16 + 10
        title_pill = (f'<rect x="{tx}" y="33" width="{18 + len(data["title"]) * 10}" height="24" rx="6" fill="{GOLD}"/>'
                      + txt(tx + (18 + len(data["title"]) * 10) / 2, 50, data["title"], size=13, fill="#2a2113",
                            weight="bold", anchor="middle"))

    main = data["main"]
    if main:
        main_rating = main["rating"]
        main_label = f"Главный рейтинг · {main['label']}"
    else:
        main_rating, main_label = "—", "Рейтинга пока нет"

    last_line = f"Был(а) в сети: {data['last_online']}" if data["last_online"] else "Chess.com"
    info = [PROFILE_LABEL]
    if data["country"]:
        info.append(data["country"])
    if data["joined"]:
        info.append(f"с {data['joined']}")
    info_line = "  ·  ".join(info)

    return f'''<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" fill="none" xmlns="{SVG_NS}">
  <defs>
    <linearGradient id="bgGrad" x1="0" y1="0" x2="{W}" y2="{H}" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#1b1a17"/>
      <stop offset="100%" stop-color="#2d2a26"/>
    </linearGradient>
    <linearGradient id="boardFade" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#1f1d1a" stop-opacity="1"/>
      <stop offset="100%" stop-color="#1f1d1a" stop-opacity="0"/>
    </linearGradient>
    <radialGradient id="glow" cx="760" cy="40" r="300" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{GREEN}" stop-opacity="0.28"/>
      <stop offset="100%" stop-color="{GREEN}" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="accentLine" x1="0" y1="0" x2="{W}" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{GREEN}"/>
      <stop offset="100%" stop-color="{GOLD}"/>
    </linearGradient>
    <clipPath id="cardClip"><rect width="{W}" height="{H}" rx="16"/></clipPath>
    <clipPath id="avatarClip"><rect x="28" y="28" width="84" height="84" rx="14"/></clipPath>
  </defs>

  <rect width="{W}" height="{H}" rx="16" fill="url(#bgGrad)"/>
  {board_layer()}
  <rect width="{W}" height="{H}" rx="16" fill="url(#glow)"/>
  <rect x="0.75" y="0.75" width="{W - 1.5}" height="{H - 1.5}" rx="15.5" fill="none" stroke="#4a4642" stroke-width="1.5"/>
  <rect x="16" y="1" width="{W - 32}" height="3" rx="1.5" fill="url(#accentLine)"/>

  {avatar}
  <rect x="26" y="26" width="88" height="88" rx="16" fill="none" stroke="{GREEN}" stroke-width="2.5"/>

  {txt(132, 56, data['name'], size=28, fill="#ffffff", weight="bold")}
  {title_pill}
  {txt(132, 80, last_line, size=14, fill=GREEN, weight="bold")}
  {txt(132, 100, info_line, size=12, fill="#9a9895")}

  {pawn(600, 28, 1.05)}
  {txt(802, 40, main_label, size=11, fill="#9a9895", anchor="end")}
  {txt(802, 92, main_rating, size=52, fill="#ffffff", weight="bold", anchor="end")}

  <line x1="28" y1="126" x2="{W - 28}" y2="126" stroke="#ffffff" stroke-opacity="0.10" stroke-width="1"/>

  {build_cards(data)}
  {build_strip(data)}
</svg>'''


if __name__ == "__main__":
    try:
        chess_data = get_chess_data()
    except Exception as e:
        # Не роняем workflow: если уже есть прежний бейдж, оставляем его как есть
        print(f"WARNING: could not update chess badge: {e}")
        sys.exit(0 if os.path.exists("chess-badge.svg") else 1)
    svg_content = build_svg(chess_data)
    with open("chess-badge.svg", "w", encoding="utf-8") as f:
        f.write(svg_content)
    print(f"Saved chess-badge.svg ({len(svg_content)} bytes)")
