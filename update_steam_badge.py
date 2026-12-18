import base64
import html
import math
import os
import subprocess
import tempfile
from datetime import datetime

import requests

STEAM_API_KEY = os.environ.get("STEAM_API_KEY", "").strip()
STEAM_ID = "76561199469143400"
DOT = chr(46)
SCHEME = "https" + chr(58) + "//"
BASE_URL = SCHEME + "api" + DOT + "steampowered" + DOT + "com"
CDN_BASES = [
    SCHEME + "shared" + DOT + "fastly" + DOT + "steamstatic" + DOT + "com/community_assets/images/",
    SCHEME + "cdn" + DOT + "akamai" + DOT + "steamstatic" + DOT + "com/steamcommunity/public/images/",
]
SVG_NS = "http" + chr(58) + "//www" + DOT + "w3" + DOT + "org/2000/svg"
PROFILE_LABEL = "steamcommunity" + DOT + "com/id/Musta17"

W, H = 830, 364
FONT = "Segoe UI, Roboto, Helvetica, Arial, sans-serif"

STATUS_MAP = {
    0: ("Не в сети", "#8f98a0"),
    1: ("В сети", "#57cbde"),
    2: ("Не беспокоить", "#e24c4c"),
    3: ("Нет на месте", "#57cbde"),
    4: ("Спит", "#57cbde"),
    5: ("Хочет обменяться", "#57cbde"),
    6: ("Хочет играть", "#57cbde"),
}

# Цвета рамки уровня как в Steam (по десяткам)
LEVEL_COLORS = [
    "#9b9b9b", "#c02942", "#d95b43", "#fecc23", "#467a3c",
    "#4e8ddb", "#7652c9", "#c252c9", "#542437", "#997c52",
]


# ---------------------------------------------------------------- network ---

def fetch_json(url):
    resp = requests.get(url, timeout=15)
    if resp.status_code != 200 or not resp.text.strip():
        raise RuntimeError(f"Steam API error: HTTP {resp.status_code}")
    return resp.json()


def safe_json(url):
    """Для необязательных данных: не роняем весь бейдж, если эндпоинт закрыт."""
    try:
        return fetch_json(url)
    except Exception as e:
        print(f"Optional request failed: {e}")
        return {}


def download_bytes(path_or_url):
    if not path_or_url:
        return None, ""
    candidates = []
    if path_or_url.startswith("//"):
        candidates.append("https" + chr(58) + path_or_url)
    elif path_or_url.startswith("http"):
        candidates.append(path_or_url)
    else:
        clean = path_or_url.lstrip("/")
        for base in CDN_BASES:
            candidates.append(base + clean)

    for url in candidates:
        try:
            r = requests.get(url, timeout=20)
            if r.status_code == 200 and r.content:
                print(f"Loaded: {url} ({len(r.content)} bytes)")
                return r.content, url.lower()
        except Exception as e:
            print(f"Failed {url}: {e}")
    return None, ""


def to_gif_b64(raw_bytes, ext, width, fps=10, colors=48, max_seconds=8):
    with tempfile.TemporaryDirectory() as tmp:
        in_path = os.path.join(tmp, f"in.{ext}")
        out_path = os.path.join(tmp, "out.gif")
        with open(in_path, "wb") as f:
            f.write(raw_bytes)
        scale = f"scale={width}:-1:flags=lanczos," if width else ""
        vf = f"fps={fps},{scale}split[s0][s1];[s0]palettegen=max_colors={colors}[p];[s1][p]paletteuse=dither=bayer"
        subprocess.run(
            ["ffmpeg", "-y", "-t", str(max_seconds), "-i", in_path, "-vf", vf, "-loop", "0", out_path],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        if os.path.exists(out_path) and os.path.getsize(out_path) > 0:
            with open(out_path, "rb") as f:
                data = f.read()
                print(f"Optimized GIF ({ext} -> gif): {len(data)} bytes")
                return base64.b64encode(data).decode("utf-8")
    return ""


def media_to_data_uri(path_or_url, width=None, optimize_gif=False, fps=10, colors=48):
    raw, lower_url = download_bytes(path_or_url)
    if not raw:
        return ""

    is_video = lower_url.endswith((".webm", ".mp4"))
    is_heavy_anim = optimize_gif and lower_url.endswith((".gif", ".png", ".apng"))

    if is_video or is_heavy_anim:
        ext = lower_url.rsplit(".", 1)[-1]
        gif_b64 = to_gif_b64(raw, ext, width, fps=fps, colors=colors)
        if gif_b64:
            return f"data:image/gif;base64,{gif_b64}"

    mime = "image/png" if lower_url.endswith((".png", ".apng")) else "image/gif" if lower_url.endswith(".gif") else "image/jpeg"
    b64 = base64.b64encode(raw).decode("utf-8")
    return f"data:{mime};base64,{b64}"


# ------------------------------------------------------------------- data ---

def fmt_hours(h):
    if h >= 100:
        return f"{h:,.0f}".replace(",", " ")
    return f"{h:.1f}"


def short(text, limit):
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def get_steam_data():
    summary_url = f"{BASE_URL}/ISteamUser/GetPlayerSummaries/v0002/?key={STEAM_API_KEY}&steamids={STEAM_ID}"
    summary = fetch_json(summary_url)["response"]["players"][0]

    level_url = f"{BASE_URL}/IPlayerService/GetSteamLevel/v1/?key={STEAM_API_KEY}&steamid={STEAM_ID}"
    level = fetch_json(level_url)["response"].get("player_level", 0)

    games_url = (
        f"{BASE_URL}/IPlayerService/GetOwnedGames/v0001/?key={STEAM_API_KEY}&steamid={STEAM_ID}"
        f"&include_played_free_games=1&include_appinfo=1&format=json"
    )
    games_resp = fetch_json(games_url).get("response", {})
    games = games_resp.get("games", [])
    game_count = games_resp.get("game_count", len(games))
    total_minutes = sum(g.get("playtime_forever", 0) for g in games)
    total_hours = round(total_minutes / 60, 1)
    played_count = sum(1 for g in games if g.get("playtime_forever", 0) > 0)

    top_raw = sorted(games, key=lambda g: g.get("playtime_forever", 0), reverse=True)[:3]
    top_games = []
    for g in top_raw:
        icon_hash = g.get("img_icon_url")
        icon_uri = ""
        if icon_hash:
            icon_uri = media_to_data_uri(f"apps/{g['appid']}/{icon_hash}.jpg")
        top_games.append({
            "name": html.escape(short(g.get("name", "Unknown"), 42)),
            "hours": round(g.get("playtime_forever", 0) / 60, 1),
            "icon_uri": icon_uri,
        })

    recent_url = f"{BASE_URL}/IPlayerService/GetRecentlyPlayedGames/v0001/?key={STEAM_API_KEY}&steamid={STEAM_ID}&format=json"
    recent_resp = fetch_json(recent_url).get("response", {})
    recent_minutes = sum(g.get("playtime_2weeks", 0) for g in recent_resp.get("games", []))
    recent_hours = round(recent_minutes / 60, 1)

    # Необязательные данные: значки и друзья (список друзей может быть скрыт)
    badges_resp = safe_json(f"{BASE_URL}/IPlayerService/GetBadges/v1/?key={STEAM_API_KEY}&steamid={STEAM_ID}").get("response", {})
    badge_count = len(badges_resp.get("badges", [])) if badges_resp else None

    friends_resp = safe_json(
        f"{BASE_URL}/ISteamUser/GetFriendList/v0001/?key={STEAM_API_KEY}&steamid={STEAM_ID}&relationship=friend"
    )
    friend_count = len(friends_resp.get("friendslist", {}).get("friends", [])) if friends_resp else None

    created = summary.get("timecreated")
    years = None
    since_year = None
    if created:
        years = round((datetime.now() - datetime.fromtimestamp(created)).days / 365.25, 1)
        since_year = datetime.fromtimestamp(created).year

    last_logoff = summary.get("lastlogoff")
    last_seen = datetime.fromtimestamp(last_logoff).strftime("%d.%m.%Y") if last_logoff else ""

    items_url = f"{BASE_URL}/IPlayerService/GetProfileItemsEquipped/v1/?key={STEAM_API_KEY}&steamid={STEAM_ID}"
    items = fetch_json(items_url).get("response", {})

    anim_avatar = items.get("animated_avatar", {})
    avatar_src = anim_avatar.get("image_small") or anim_avatar.get("movie_webm") or anim_avatar.get("image_large") or ""
    avatar_uri = media_to_data_uri(avatar_src, width=128, optimize_gif=True, fps=12, colors=64) or media_to_data_uri(summary["avatarfull"])

    frame_item = items.get("avatar_frame", {})
    frame_src = frame_item.get("image_small") or frame_item.get("image_large") or ""
    frame_uri = media_to_data_uri(frame_src, width=140, optimize_gif=True, fps=10, colors=48)

    bg_item = items.get("mini_profile_background", {}) or items.get("profile_background", {})
    bg_src = bg_item.get("movie_webm") or bg_item.get("image_large") or ""
    # Фон затемнён и растянут, поэтому узкого размера достаточно — так файл остаётся лёгким
    bg_uri = media_to_data_uri(bg_src, width=560, optimize_gif=True, fps=6, colors=32)

    return {
        "name": html.escape(summary.get("personaname", "Musta")),
        "state": summary.get("personastate", 0),
        "game": html.escape(summary.get("gameextrainfo", "")),
        "country": html.escape(summary.get("loccountrycode", "")),
        "level": level,
        "game_count": game_count,
        "played_count": played_count,
        "total_hours": total_hours,
        "recent_hours": recent_hours,
        "badge_count": badge_count,
        "friend_count": friend_count,
        "years": years,
        "since_year": since_year,
        "last_seen": last_seen,
        "top_games": top_games,
        "avatar_uri": avatar_uri,
        "frame_uri": frame_uri,
        "bg_uri": bg_uri,
    }


# -------------------------------------------------------------------- svg ---

def txt(x, y, content, size=12, fill="#c7d5e0", weight="normal", anchor="start", extra=""):
    return (
        f'<text x="{x}" y="{y}" fill="{fill}" font-family="{FONT}" font-size="{size}" '
        f'font-weight="{weight}" text-anchor="{anchor}" {extra}>{content}</text>'
    )


def build_tiles(data):
    def val(v, suffix=""):
        return "—" if v is None else f"{v}{suffix}"

    tiles = [
        ("Игр в библиотеке", f"{data['game_count']}", "#ffffff"),
        ("Часов всего", fmt_hours(data["total_hours"]), "#66c0f4"),
        ("За 2 недели", fmt_hours(data["recent_hours"]), "#a4d007"),
        ("Значков", val(data["badge_count"]), "#ffd35c"),
        ("Друзей", val(data["friend_count"]), "#c28cff"),
        ("Лет в Steam", val(data["years"]), "#ff8a65"),
    ]

    gap = 12
    left = 28
    total_w = W - 2 * left
    tile_w = (total_w - gap * (len(tiles) - 1)) / len(tiles)
    y = 148
    out = []
    for i, (label, value, color) in enumerate(tiles):
        x = left + i * (tile_w + gap)
        out.append(
            f'<rect x="{x:.1f}" y="{y}" width="{tile_w:.1f}" height="64" rx="10" '
            f'fill="#ffffff" fill-opacity="0.045" stroke="{color}" stroke-opacity="0.28" stroke-width="1"/>'
        )
        out.append(f'<rect x="{x + 12:.1f}" y="{y + 14}" width="3" height="22" rx="1.5" fill="{color}"/>')
        out.append(txt(f"{x + 24:.1f}", y + 33, value, size=22, fill=color, weight="bold"))
        out.append(txt(f"{x + 14:.1f}", y + 54, label, size=11, fill="#9fb2c2"))
    return "\n  ".join(out)


def build_top_games(data):
    games = data["top_games"]
    if not games:
        return txt(28, 262, "Нет данных об играх", size=12, fill="#8f98a0")

    max_hours = max(g["hours"] for g in games) or 1
    out = [txt(28, 244, "Больше всего времени", size=13, fill="#ffffff", weight="bold")]
    bar_x, bar_w = 64, 400
    medal = ["#ffd35c", "#c7d5e0", "#d9935b"]
    for i, g in enumerate(games):
        y = 258 + i * 30
        if g["icon_uri"]:
            out.append(f'<image x="28" y="{y}" width="26" height="26" href="{g["icon_uri"]}" clip-path="url(#iconClip{i})"/>')
        else:
            out.append(f'<rect x="28" y="{y}" width="26" height="26" rx="5" fill="#2a475e"/>')
        out.append(f'<rect x="28" y="{y}" width="26" height="26" rx="5" fill="none" stroke="{medal[i]}" stroke-opacity="0.8" stroke-width="1.2"/>')
        out.append(txt(bar_x, y + 11, g["name"], size=12, fill="#ffffff", weight="600"))
        out.append(txt(bar_x + bar_w + 60, y + 11, f"{fmt_hours(g['hours'])} ч", size=12, fill=medal[i], weight="bold", anchor="end"))
        fill_w = max(6, bar_w * g["hours"] / max_hours)
        out.append(f'<rect x="{bar_x}" y="{y + 17}" width="{bar_w}" height="6" rx="3" fill="#ffffff" fill-opacity="0.08"/>')
        out.append(f'<rect x="{bar_x}" y="{y + 17}" width="{fill_w:.1f}" height="6" rx="3" fill="url(#barGrad)"/>')
    return "\n  ".join(out)


def build_ring(data):
    total = data["game_count"] or 1
    played = data["played_count"]
    pct = round(played * 100 / total)
    r = 36
    circ = 2 * math.pi * r
    dash = circ * played / total
    cx, cy = 660, 293
    return f'''
  <circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#ffffff" stroke-opacity="0.08" stroke-width="10"/>
  <circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="url(#ringGrad)" stroke-width="10" stroke-linecap="round"
          stroke-dasharray="{dash:.1f} {circ:.1f}" transform="rotate(-90 {cx} {cy})"/>
  {txt(cx, cy + 6, f"{pct}%", size=18, fill="#ffffff", weight="bold", anchor="middle")}
  {txt(716, cy - 14, "Запущено игр", size=11, fill="#9fb2c2")}
  {txt(716, cy + 6, f"{played} из {data['game_count']}", size=15, fill="#ffffff", weight="bold")}
  {txt(716, cy + 24, f"Не тронуто: {data['game_count'] - played}", size=11, fill="#8f98a0")}'''


def build_svg(data):
    if data["game"]:
        status_text = f"В игре: {data['game']}"
        status_color = "#a4d007"
    else:
        status_text, status_color = STATUS_MAP.get(data["state"], ("Не в сети", "#8f98a0"))
        if data["state"] == 0 and data["last_seen"]:
            status_text += f" · был(а) {data['last_seen']}"

    info_parts = [PROFILE_LABEL]
    if data["country"]:
        info_parts.append(data["country"])
    if data["since_year"]:
        info_parts.append(f"в Steam с {data['since_year']}")
    info_line = "  ·  ".join(info_parts)

    level = data["level"]
    lvl_color = LEVEL_COLORS[min(level // 10, len(LEVEL_COLORS) - 1)]

    bg_layer = ""
    if data["bg_uri"]:
        bg_layer = f'''
  <image x="0" y="0" width="{W}" height="{H}" href="{data['bg_uri']}" preserveAspectRatio="xMidYMid slice" clip-path="url(#cardClip)"/>
  <rect width="{W}" height="{H}" rx="16" fill="#10151c" fill-opacity="0.72"/>'''

    if data["frame_uri"]:
        frame_layer = f'<image x="18" y="18" width="112" height="112" href="{data["frame_uri"]}"/>'
    else:
        frame_layer = f'<rect x="28" y="28" width="92" height="92" rx="10" fill="none" stroke="{status_color}" stroke-width="2.5"/>'

    icon_clips = "\n    ".join(
        f'<clipPath id="iconClip{i}"><rect x="28" y="{258 + i * 30}" width="26" height="26" rx="5"/></clipPath>'
        for i in range(3)
    )

    return f'''<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" fill="none" xmlns="{SVG_NS}">
  <defs>
    <linearGradient id="bgGrad" x1="0" y1="0" x2="{W}" y2="{H}" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#10151c"/>
      <stop offset="55%" stop-color="#1b2838"/>
      <stop offset="100%" stop-color="#2a475e"/>
    </linearGradient>
    <radialGradient id="glow" cx="790" cy="40" r="360" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{lvl_color}" stop-opacity="0.30"/>
      <stop offset="100%" stop-color="{lvl_color}" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="glow2" cx="0" cy="{H}" r="320" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#66c0f4" stop-opacity="0.16"/>
      <stop offset="100%" stop-color="#66c0f4" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="accentLine" x1="0" y1="0" x2="{W}" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#66c0f4"/>
      <stop offset="60%" stop-color="#1999ff" stop-opacity="0.6"/>
      <stop offset="100%" stop-color="{lvl_color}"/>
    </linearGradient>
    <linearGradient id="barGrad" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#1999ff"/>
      <stop offset="100%" stop-color="#66c0f4"/>
    </linearGradient>
    <linearGradient id="ringGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#a4d007"/>
      <stop offset="100%" stop-color="#57cbde"/>
    </linearGradient>
    <clipPath id="cardClip"><rect width="{W}" height="{H}" rx="16"/></clipPath>
    <clipPath id="avatarClip"><rect x="28" y="28" width="92" height="92" rx="10"/></clipPath>
    {icon_clips}
  </defs>

  <rect width="{W}" height="{H}" rx="16" fill="url(#bgGrad)"/>{bg_layer}
  <rect width="{W}" height="{H}" rx="16" fill="url(#glow)"/>
  <rect width="{W}" height="{H}" rx="16" fill="url(#glow2)"/>
  <rect x="0.75" y="0.75" width="{W - 1.5}" height="{H - 1.5}" rx="15.5" fill="none" stroke="#3d6c8e" stroke-width="1.5"/>
  <rect x="16" y="1" width="{W - 32}" height="3" rx="1.5" fill="url(#accentLine)"/>

  <image x="28" y="28" width="92" height="92" href="{data['avatar_uri']}" clip-path="url(#avatarClip)" preserveAspectRatio="xMidYMid slice"/>
  {frame_layer}
  <circle cx="122" cy="122" r="9" fill="{status_color}" stroke="#1b2838" stroke-width="3"/>

  {txt(150, 56, data['name'], size=30, fill="#ffffff", weight="bold")}
  {txt(150, 82, status_text, size=15, fill=status_color, weight="bold")}
  {txt(150, 104, info_line, size=12, fill="#9fb2c2")}

  <circle cx="762" cy="72" r="40" fill="#10151c" fill-opacity="0.85"/>
  <circle cx="762" cy="72" r="40" fill="none" stroke="{lvl_color}" stroke-width="5"/>
  <circle cx="762" cy="72" r="46" fill="none" stroke="{lvl_color}" stroke-opacity="0.25" stroke-width="2"/>
  {txt(762, 66, "Уровень", size=10, fill="#9fb2c2", anchor="middle")}
  {txt(762, 92, level, size=28, fill="#ffffff", weight="bold", anchor="middle")}

  <line x1="28" y1="132" x2="{W - 28}" y2="132" stroke="#66c0f4" stroke-opacity="0.22" stroke-width="1"/>

  {build_tiles(data)}

  <line x1="28" y1="226" x2="{W - 28}" y2="226" stroke="#66c0f4" stroke-opacity="0.22" stroke-width="1"/>

  {build_top_games(data)}
  {build_ring(data)}
</svg>'''


if __name__ == "__main__":
    steam_data = get_steam_data()
    svg_content = build_svg(steam_data)
    with open("steam-badge.svg", "w", encoding="utf-8") as f:
        f.write(svg_content)
    print(f"Saved steam-badge.svg ({len(svg_content)} bytes)")
