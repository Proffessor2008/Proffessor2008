import base64
import html
import os
import subprocess
import tempfile
import requests

STEAM_API_KEY = os.environ["STEAM_API_KEY"].strip()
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

STATUS_MAP = {
    0: ("Не в сети", "#8f98a0"),
    1: ("В сети", "#57cbde"),
    2: ("Не беспокоить", "#e24c4c"),
    3: ("Нет на месте", "#57cbde"),
    4: ("Спит", "#57cbde"),
    5: ("Хочет обменяться", "#57cbde"),
    6: ("Хочет играть", "#57cbde"),
}

def fetch_json(url):
    resp = requests.get(url, timeout=15)
    if resp.status_code != 200 or not resp.text.strip():
        raise RuntimeError(f"Steam API error: HTTP {resp.status_code}")
    return resp.json()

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

def to_gif_b64(raw_bytes, ext, width, fps=10, colors=48):
    with tempfile.TemporaryDirectory() as tmp:
        in_path = os.path.join(tmp, f"in.{ext}")
        out_path = os.path.join(tmp, "out.gif")
        with open(in_path, "wb") as f:
            f.write(raw_bytes)
        scale = f"scale={width}:-1:flags=lanczos," if width else ""
        vf = f"fps={fps},{scale}split[s0][s1];[s0]palettegen=max_colors={colors}[p];[s1][p]paletteuse=dither=bayer"
        subprocess.run(
            ["ffmpeg", "-y", "-i", in_path, "-vf", vf, "-loop", "0", out_path],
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

def get_steam_data():
    summary_url = f"{BASE_URL}/ISteamUser/GetPlayerSummaries/v0002/?key={STEAM_API_KEY}&steamids={STEAM_ID}"
    summary = fetch_json(summary_url)["response"]["players"][0]

    level_url = f"{BASE_URL}/IPlayerService/GetSteamLevel/v1/?key={STEAM_API_KEY}&steamid={STEAM_ID}"
    level = fetch_json(level_url)["response"].get("player_level", 0)

    games_url = f"{BASE_URL}/IPlayerService/GetOwnedGames/v0001/?key={STEAM_API_KEY}&steamid={STEAM_ID}&include_played_free_games=1&format=json"
    games_resp = fetch_json(games_url).get("response", {})
    game_count = games_resp.get("game_count", 0)
    total_minutes = sum(g.get("playtime_forever", 0) for g in games_resp.get("games", []))
    total_hours = round(total_minutes / 60, 1)

    recent_url = f"{BASE_URL}/IPlayerService/GetRecentlyPlayedGames/v0001/?key={STEAM_API_KEY}&steamid={STEAM_ID}&format=json"
    recent_resp = fetch_json(recent_url).get("response", {})
    recent_minutes = sum(g.get("playtime_2weeks", 0) for g in recent_resp.get("games", []))
    recent_hours = round(recent_minutes / 60, 1)

    items_url = f"{BASE_URL}/IPlayerService/GetProfileItemsEquipped/v1/?key={STEAM_API_KEY}&steamid={STEAM_ID}"
    items = fetch_json(items_url).get("response", {})

    anim_avatar = items.get("animated_avatar", {})
    avatar_src = anim_avatar.get("image_small") or anim_avatar.get("movie_webm") or anim_avatar.get("image_large") or ""
    avatar_uri = media_to_data_uri(avatar_src, width=84, optimize_gif=True, fps=12, colors=64) or media_to_data_uri(summary["avatarfull"])

    frame_item = items.get("avatar_frame", {})
    frame_src = frame_item.get("image_small") or frame_item.get("image_large") or ""
    frame_uri = media_to_data_uri(frame_src, width=104, optimize_gif=True, fps=10, colors=48)

    bg_item = items.get("mini_profile_background", {}) or items.get("profile_background", {})
    bg_src = bg_item.get("movie_webm") or bg_item.get("image_large") or ""
    bg_uri = media_to_data_uri(bg_src, width=360, optimize_gif=True, fps=8, colors=40)

    return {
        "name": html.escape(summary.get("personaname", "Musta")),
        "state": summary.get("personastate", 0),
        "game": html.escape(summary.get("gameextrainfo", "")),
        "level": level,
        "game_count": game_count,
        "total_hours": total_hours,
        "recent_hours": recent_hours,
        "avatar_uri": avatar_uri,
        "frame_uri": frame_uri,
        "bg_uri": bg_uri,
    }

def build_svg(data):
    if data["game"]:
        status_text = f"В игре: {data['game']}"
        status_color = "#a4d007"
    else:
        status_text, status_color = STATUS_MAP.get(data["state"], ("Не в сети", "#8f98a0"))

    bg_layer = ""
    if data["bg_uri"]:
        bg_layer = f'''
  <image x="0" y="0" width="460" height="145" href="{data['bg_uri']}" preserveAspectRatio="xMidYMid slice" clip-path="url(#cardClip)"/>
  <rect width="460" height="145" rx="8" fill="#171a21" fill-opacity="0.58"/>'''

    frame_layer = ""
    if data["frame_uri"]:
        frame_layer = f'''
  <image x="10" y="10" width="88" height="88" href="{data['frame_uri']}"/>'''
    else:
        frame_layer = f'''
  <rect x="18" y="18" width="72" height="72" rx="6" fill="none" stroke="{status_color}" stroke-width="2"/>'''

    return f'''<svg width="460" height="145" viewBox="0 0 460 145" fill="none" xmlns="{SVG_NS}">
  <defs>
    <linearGradient id="bgGrad" x1="0" y1="0" x2="460" y2="145" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#171a21"/>
      <stop offset="55%" stop-color="#1b2838"/>
      <stop offset="100%" stop-color="#2a475e"/>
    </linearGradient>
    <linearGradient id="accentLine" x1="0" y1="0" x2="460" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#66c0f4"/>
      <stop offset="100%" stop-color="#1999ff" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="cardClip">
      <rect width="460" height="145" rx="8"/>
    </clipPath>
    <clipPath id="avatarClip">
      <rect x="18" y="18" width="72" height="72" rx="6"/>
    </clipPath>
  </defs>

  <rect width="460" height="145" rx="8" fill="url(#bgGrad)"/>{bg_layer}
  <rect width="460" height="145" rx="8" fill="none" stroke="#3d6c8e" stroke-width="1.5"/>
  <rect x="1" y="1" width="458" height="2" rx="1" fill="url(#accentLine)"/>

  <image x="18" y="18" width="72" height="72" href="{data['avatar_uri']}" clip-path="url(#avatarClip)"/>{frame_layer}
  <circle cx="88" cy="88" r="6" fill="{status_color}" stroke="#1b2838" stroke-width="2"/>

  <text x="108" y="40" fill="#ffffff" font-family="Segoe UI, Roboto, Arial, sans-serif" font-size="20" font-weight="bold">{data['name']}</text>
  <text x="108" y="59" fill="{status_color}" font-family="Segoe UI, Roboto, Arial, sans-serif" font-size="12" font-weight="bold">{status_text}</text>
  <text x="108" y="77" fill="#c7d5e0" font-family="Segoe UI, Roboto, Arial, sans-serif" font-size="11">{PROFILE_LABEL}</text>

  <rect x="374" y="18" width="68" height="30" rx="15" fill="#171a21" fill-opacity="0.85" stroke="#8f98a0" stroke-width="1.5"/>
  <text x="408" y="37" fill="#ffffff" font-family="Segoe UI, Roboto, Arial, sans-serif" font-size="12" font-weight="bold" text-anchor="middle">LVL {data['level']}</text>

  <line x1="18" y1="104" x2="442" y2="104" stroke="#66c0f4" stroke-opacity="0.25" stroke-width="1"/>

  <text x="18" y="126" fill="#c7d5e0" font-family="Segoe UI, Roboto, Arial, sans-serif" font-size="11">ИГР: <tspan fill="#ffffff" font-weight="bold">{data['game_count']}</tspan></text>
  <text x="115" y="126" fill="#c7d5e0" font-family="Segoe UI, Roboto, Arial, sans-serif" font-size="11">ВСЕГО ЧАСОВ: <tspan fill="#66c0f4" font-weight="bold">{data['total_hours']} ч.</tspan></text>
  <text x="275" y="126" fill="#c7d5e0" font-family="Segoe UI, Roboto, Arial, sans-serif" font-size="11">ЗА 2 НЕД.: <tspan fill="#a4d007" font-weight="bold">{data['recent_hours']} ч.</tspan></text>
</svg>'''

if __name__ == "__main__":
    steam_data = get_steam_data()
    svg_content = build_svg(steam_data)
    with open("steam-badge.svg", "w", encoding="utf-8") as f:
        f.write(svg_content)
    print(f"Saved steam-badge.svg ({len(svg_content)} bytes)")
