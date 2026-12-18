import base64
import html
import os
import requests

STEAM_API_KEY = os.environ["STEAM_API_KEY"].strip()
STEAM_ID = "76561199469143400"
BASE_URL = "https://" + "api." + "steampowered.com"
SVG_NS = "http://" + "www.w3.org" + "/2000/svg"
PROFILE_LABEL = "steamcommunity.com" + "/id/Musta17"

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
        raise RuntimeError(f"Steam API error: HTTP {resp.status_code} | Body: {resp.text[:200]}")
    return resp.json()

def get_steam_data():
    summary_url = f"{BASE_URL}/ISteamUser/GetPlayerSummaries/v0002/?key={STEAM_API_KEY}&steamids={STEAM_ID}"
    players = fetch_json(summary_url).get("response", {}).get("players", [])
    if not players:
        raise RuntimeError("Steam API вернул пустой список игроков. Проверь STEAM_ID.")
    summary = players[0]

    level_url = f"{BASE_URL}/IPlayerService/GetSteamLevel/v1/?key={STEAM_API_KEY}&steamid={STEAM_ID}"
    level = fetch_json(level_url).get("response", {}).get("player_level", 0)

    games_url = f"{BASE_URL}/IPlayerService/GetOwnedGames/v0001/?key={STEAM_API_KEY}&steamid={STEAM_ID}&include_played_free_games=1&format=json"
    games_resp = fetch_json(games_url).get("response", {})
    game_count = games_resp.get("game_count", 0)
    total_minutes = sum(g.get("playtime_forever", 0) for g in games_resp.get("games", []))
    total_hours = round(total_minutes / 60, 1)

    recent_url = f"{BASE_URL}/IPlayerService/GetRecentlyPlayedGames/v0001/?key={STEAM_API_KEY}&steamid={STEAM_ID}&format=json"
    recent_resp = fetch_json(recent_url).get("response", {})
    recent_minutes = sum(g.get("playtime_2weeks", 0) for g in recent_resp.get("games", []))
    recent_hours = round(recent_minutes / 60, 1)

    avatar_bytes = requests.get(summary["avatarfull"], timeout=15).content
    avatar_b64 = base64.b64encode(avatar_bytes).decode("utf-8")

    return {
        "name": html.escape(summary.get("personaname", "Musta")),
        "state": summary.get("personastate", 0),
        "game": html.escape(summary.get("gameextrainfo", "")),
        "level": level,
        "game_count": game_count,
        "total_hours": total_hours,
        "recent_hours": recent_hours,
        "avatar_b64": avatar_b64,
    }

def build_svg(data):
    if data["game"]:
        status_text = f"В игре: {data['game']}"
        status_color = "#a4d007"
    else:
        status_text, status_color = STATUS_MAP.get(data["state"], ("Не в сети", "#8f98a0"))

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
    <clipPath id="avatarClip">
      <rect x="18" y="18" width="72" height="72" rx="6"/>
    </clipPath>
  </defs>

  <rect width="460" height="145" rx="8" fill="url(#bgGrad)" stroke="#3d6c8e" stroke-width="1.5"/>
  <rect x="1" y="1" width="458" height="2" rx="1" fill="url(#accentLine)"/>

  <image x="18" y="18" width="72" height="72" href="data:image/jpeg;base64,{data['avatar_b64']}" clip-path="url(#avatarClip)"/>
  <rect x="18" y="18" width="72" height="72" rx="6" fill="none" stroke="{status_color}" stroke-width="2"/>
  <circle cx="88" cy="88" r="6" fill="{status_color}" stroke="#1b2838" stroke-width="2"/>

  <text x="106" y="40" fill="#ffffff" font-family="Segoe UI, Roboto, Arial, sans-serif" font-size="20" font-weight="bold">{data['name']}</text>
  <text x="106" y="59" fill="{status_color}" font-family="Segoe UI, Roboto, Arial, sans-serif" font-size="12" font-weight="bold">{status_text}</text>
  <text x="106" y="77" fill="#8f98a0" font-family="Segoe UI, Roboto, Arial, sans-serif" font-size="11">{PROFILE_LABEL}</text>

  <rect x="374" y="18" width="68" height="30" rx="15" fill="#171a21" stroke="#8f98a0" stroke-width="1.5"/>
  <text x="408" y="37" fill="#ffffff" font-family="Segoe UI, Roboto, Arial, sans-serif" font-size="12" font-weight="bold" text-anchor="middle">LVL {data['level']}</text>

  <line x1="18" y1="104" x2="442" y2="104" stroke="#2a475e" stroke-width="1"/>

  <text x="18" y="126" fill="#8f98a0" font-family="Segoe UI, Roboto, Arial, sans-serif" font-size="11">ИГР: <tspan fill="#ffffff" font-weight="bold">{data['game_count']}</tspan></text>
  <text x="115" y="126" fill="#8f98a0" font-family="Segoe UI, Roboto, Arial, sans-serif" font-size="11">ВСЕГО ЧАСОВ: <tspan fill="#66c0f4" font-weight="bold">{data['total_hours']} ч.</tspan></text>
  <text x="275" y="126" fill="#8f98a0" font-family="Segoe UI, Roboto, Arial, sans-serif" font-size="11">ЗА 2 НЕД.: <tspan fill="#a4d007" font-weight="bold">{data['recent_hours']} ч.</tspan></text>
</svg>'''

if __name__ == "__main__":
    steam_data = get_steam_data()
    svg_content = build_svg(steam_data)
    with open("steam-badge.svg", "w", encoding="utf-8") as f:
        f.write(svg_content)
