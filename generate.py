#!/usr/bin/env python3
"""Generate the Crema dashboard image automatically (GitHub Actions).

Data sources:
- Weather: Open-Meteo forecast API (no key/signup needed).
- News: 연합뉴스 RSS (https://www.yna.co.kr/rss/news.xml)
- FX: Naver 하나은행 고시 (원·달러 1달러, 원·엔 100엔), with the last
  successful values kept in data/fx.json as a fallback.

Outputs (repo root): dashboard.png, dashboard.png.b64 (base64 text the
Crema app fetches from the fixed raw URL), data/YYYY-MM-DD.json snapshot
(dashboard JSON + hourly rain forecast, for comparing rain timing with
actual weather later), data/fx.json.

On any failure the script exits non-zero and writes nothing, so the
workflow commits nothing and the last good image stays at the fixed URL.

Local test with a weather fixture:
    python3 generate.py --fixture tests/openmeteo_fixture.json
  (news/FX are still fetched live; output goes to the repo root)
"""
import argparse
import base64
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
ROOT = os.path.dirname(os.path.abspath(__file__))
CITIES = [("창원", 35.228, 128.681), ("거제", 34.880, 128.621)]
WEEKDAYS = ["월요일", "화요일", "수요일", "목요일", "금요일", "토요일", "일요일"]


def http_get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "crema-dashboard/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


# ---------------------------------------------------------------- weather
# Open-Meteo (https://open-meteo.com), free for personal use, no API key.
WMO = {0: "맑음", 1: "맑음", 2: "구름많음", 3: "흐림", 45: "안개", 48: "안개",
       51: "비", 53: "비", 55: "비", 56: "비", 57: "비",
       61: "비", 63: "비", 65: "비", 66: "비", 67: "비",
       71: "눈", 73: "눈", 75: "눈", 77: "눈",
       80: "소나기", 81: "소나기", 82: "소나기", 85: "눈", 86: "눈",
       95: "천둥번개", 96: "천둥번개", 99: "천둥번개"}
RAIN_CODES = {51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82, 95, 96, 99}
SNOW_CODES = {71, 73, 75, 77, 85, 86}


def fetch_weather(lat, lon):
    params = {
        "latitude": lat, "longitude": lon,
        "current": "temperature_2m,weather_code",
        "hourly": "temperature_2m,weather_code,precipitation_probability,precipitation",
        "daily": "temperature_2m_max,temperature_2m_min,weather_code",
        "timezone": "Asia/Seoul", "forecast_days": "1",
    }
    url = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(params)
    return json.loads(http_get(url).decode("utf-8"))


def city_weather(name, data, now):
    hourly = data["hourly"]
    times = hourly["time"]
    today = now.strftime("%Y-%m-%d")
    idx = [i for i, t in enumerate(times) if t.startswith(today)]
    if not idx:
        raise RuntimeError("%s: no hourly forecast for today" % name)
    cur = data.get("current") or {}
    temp = cur.get("temperature_2m")
    code = cur.get("weather_code")
    if temp is None:
        i = next((i for i in idx if int(times[i][11:13]) >= now.hour), idx[-1])
        temp = hourly["temperature_2m"][i]
        code = hourly["weather_code"][i]
    daily = data["daily"]
    tmx = daily["temperature_2m_max"][0]
    tmn = daily["temperature_2m_min"][0]

    rain = []  # (hour, kind, probability %, mm)
    for i in idx:
        c = hourly["weather_code"][i]
        prob = hourly["precipitation_probability"][i] or 0
        mm = hourly["precipitation"][i] or 0.0
        if c in RAIN_CODES or c in SNOW_CODES or mm > 0:
            kind = "눈" if c in SNOW_CODES else "비"
            rain.append((int(times[i][11:13]), kind, int(prob), float(mm)))
    upcoming = [r for r in rain if r[0] >= now.hour]
    if upcoming:
        first = upcoming[0]
        strongest = max(upcoming, key=lambda r: (r[3], r[2]))
        if strongest[0] > now.hour and (strongest[3] > 0 or strongest[2] >= 60):
            note = "%d~%d시 %s 가장 강할 전망" % (strongest[0], strongest[0] + 1, first[1])
        elif first[0] > now.hour:
            note = "%d~%d시부터 %s 전망" % (first[0], first[0] + 1, first[1])
        elif rain[-1][0] > now.hour:
            note = "지금 %s, %d~%d시쯤 그칠 전망" % (first[1], rain[-1][0],
                                                  min(rain[-1][0] + 1, 24))
        else:
            note = "지금 %s 오고 있어요" % first[1]
    elif rain:
        note = "%s는 지나갔어요" % rain[0][1]
    else:
        afternoon = [i for i in idx if 12 <= int(times[i][11:13]) <= 18]
        sky = WMO.get(hourly["weather_code"][afternoon[len(afternoon) // 2]],
                      "맑음") if afternoon else WMO.get(code, "맑음")
        note = "비 소식 없어요 · 오후 %s" % sky

    city = {
        "name": name,
        "temp": "%d°" % round(float(temp)),
        "condition": WMO.get(code, "흐림"),
        "high": "%d°" % round(float(tmx)),
        "low": "%d°" % round(float(tmn)),
        "note": note,
    }
    hourly_out = [{"hour": int(times[i][11:13]),
                   "weather_code": hourly["weather_code"][i],
                   "pop": hourly["precipitation_probability"][i],
                   "precipitation_mm": hourly["precipitation"][i],
                   "tmp": hourly["temperature_2m"][i]} for i in idx]
    return city, hourly_out


# ---------------------------------------------------------------- news
SKIP_PREFIXES = ("[표]", "[인사]", "[부고]", "[게시판]", "[동정]", "[영상]",
                 "[포토]", "[그래픽]", "[날씨]")


def shorten(title, limit=34):
    """Shorten a headline to one dashboard line, keeping the meaning."""
    t = re.sub(r"\(종합\)$", "", title).strip()
    t = t.replace('"', "").replace("'", "‘", 1)
    if "'" in t:
        t = t.replace("'", "’", 1)
    t = re.sub(r"^\[[^\]]+\]\s*", "", t)
    if len(t) <= 26:
        return t
    for sep in ("…", "·", "—", ","):
        head = t.split(sep)[0].strip()
        if 12 <= len(head) <= limit:
            return head
    return t[:limit].rstrip() + "…"


def fetch_news():
    root = ET.fromstring(http_get("https://www.yna.co.kr/rss/news.xml"))
    titles, seen = [], set()
    for item in root.iter("item"):
        title = html.unescape(re.sub(r"<[^>]+>", "", item.findtext("title") or "")).strip()
        title = re.sub(r"\s+", " ", title)
        if not title or title in seen:
            continue
        if title.startswith(SKIP_PREFIXES) or "소식]" in title[:12]:
            continue
        if len(title) < 12:
            continue
        seen.add(title)
        titles.append(title)
    if len(titles) < 3:
        raise RuntimeError("news: only %d usable headlines" % len(titles))
    # Main slot: prefer a substantial national story, but keep it short
    # enough for one dashboard line.
    def score(t):
        s = 0
        if t.endswith("(종합)"):
            s += 3
        for kw in ("대통령", "정부", "국회", "정상회담", "헌재", "선거", "총리"):
            if kw in t:
                s += 2
        for kw in ("누출", "산사태", "화재", "사고", "실종", "방제", "통제"):
            if kw in t:
                s -= 3
        if len(t) > 34:
            s -= (len(t) - 34) // 6
        return s
    main = max(titles[:30], key=score)
    rest = [t for t in titles if t != main][:2]
    return shorten(main), [shorten(t) for t in rest]


# ---------------------------------------------------------------- FX
def fetch_fx_one(code):
    data = json.loads(http_get(
        "https://api.stock.naver.com/marketindex/exchange/" + code).decode("utf-8"))
    info = data["exchangeInfo"]
    value = float(str(info["closePrice"]).replace(",", ""))
    change = float(str(info["fluctuations"]).replace(",", ""))
    ftype = (info.get("fluctuationsType") or {}).get("text", "")
    if ftype == "하락":
        change = -abs(change)
    elif ftype == "상승":
        change = abs(change)
    base = str(info["localTradedAt"])[:10]  # YYYY-MM-DD
    return value, change, base


def fetch_fx(now):
    fx_path = os.path.join(ROOT, "data", "fx.json")
    try:
        usd_v, usd_c, usd_base = fetch_fx_one("FX_USDKRW")
        jpy_v, jpy_c, jpy_base = fetch_fx_one("FX_JPYKRW")
        base = min(usd_base, jpy_base)
        fx = {"usd": {"value": usd_v, "change": usd_c},
              "jpy100": {"value": jpy_v, "change": jpy_c},
              "base_date_iso": base}
        os.makedirs(os.path.dirname(fx_path), exist_ok=True)
        with open(fx_path, "w", encoding="utf-8") as fh:
            json.dump(fx, fh, ensure_ascii=False, indent=1)
    except Exception:
        if not os.path.exists(fx_path):
            raise
        with open(fx_path, encoding="utf-8") as fh:
            fx = json.load(fh)
    base_date = datetime.strptime(fx["base_date_iso"], "%Y-%m-%d")
    # Naver 하나은행 고시: fluctuations is vs the previous day's final
    # posted rate (전일 대비), verified against 2026-12-15/16 values.
    return {"usd": fx["usd"], "jpy100": fx["jpy100"],
            "base_date": "%d월 %d일" % (base_date.month, base_date.day),
            "date_short": "%d/%d" % (base_date.month, base_date.day),
            "source": "하나은행 고시",
            "is_today": fx["base_date_iso"] == now.strftime("%Y-%m-%d")}



# ---------------------------------------------------------------- stock
def fetch_stock(now):
    """Cerebras (CBRS) regular-session close from Nasdaq historical rows.

    Returns dict or None (line omitted) — never fails the dashboard.
    Last good values are kept in data/stock.json as a fallback.
    """
    path = os.path.join(ROOT, "data", "stock.json")
    try:
        from datetime import date, timedelta as td
        frm = (now.date() - td(days=14)).isoformat()
        url = ("https://api.nasdaq.com/api/quote/CBRS/historical"
               "?assetclass=stocks&fromdate=%s&limit=9999" % frm)
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
            "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        rows = data["data"]["tradesTable"]["rows"]
        if len(rows) < 2:
            raise RuntimeError("not enough CBRS rows")
        close = float(rows[0]["close"].replace("$", "").replace(",", ""))
        prev = float(rows[1]["close"].replace("$", "").replace(",", ""))
        m, d, _y = rows[0]["date"].split("/")
        stock = {"name": "세레브라스", "close": close,
                 "change_pct": (close - prev) / prev * 100.0,
                 "date": "%d/%d" % (int(m), int(d))}
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(stock, fh, ensure_ascii=False, indent=1)
        return stock
    except Exception:
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                return json.load(fh)
        return None

# ---------------------------------------------------------------- quote
def pick_quote(now):
    with open(os.path.join(ROOT, "quotes.json"), encoding="utf-8") as fh:
        quotes = json.load(fh)
    idx = now.toordinal() % len(quotes)
    return quotes[idx]


# ---------------------------------------------------------------- main
def build(now, fixture=None):
    cities, hourly_all = [], {}
    for name, lat, lon in CITIES:
        if fixture:
            with open(fixture, encoding="utf-8") as fh:
                wdata = json.load(fh)
        else:
            wdata = fetch_weather(lat, lon)
        city, hourly = city_weather(name, wdata, now)
        cities.append(city)
        hourly_all[name] = hourly

    main_news, headlines = fetch_news()
    data = {
        "date": "%d년 %d월 %d일" % (now.year, now.month, now.day),
        "weekday": WEEKDAYS[now.weekday()],
        "cities": cities,
        "main_news": main_news,
        "headlines": headlines,
        "fx": fetch_fx(now),
        "stock": fetch_stock(now),
        "generated": "%d/%d %02d:%02d 기준" % (now.month, now.day, now.hour, now.minute),
        "quote": pick_quote(now),
    }
    return data, hourly_all


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixture", help="Open-Meteo response JSON fixture (local test)")
    ap.add_argument("--out-dir", default=ROOT)
    args = ap.parse_args(argv)
    now = datetime.now(KST)
    data, hourly = build(now, fixture=args.fixture)

    sys.path.insert(0, ROOT)
    import make_dashboard_daily
    os.makedirs(args.out_dir, exist_ok=True)
    png_path = os.path.join(args.out_dir, "dashboard.png")
    make_dashboard_daily.render(data, png_path)
    with open(png_path, "rb") as fh:
        png = fh.read()
    with open(os.path.join(args.out_dir, "dashboard.png.b64"), "w") as fh:
        fh.write(base64.encodebytes(png).decode("ascii"))
    data_dir = os.path.join(args.out_dir, "data")
    os.makedirs(data_dir, exist_ok=True)
    snapshot = {"dashboard": data, "hourly_rain_forecast": hourly,
                "generated_at": now.isoformat()}
    with open(os.path.join(data_dir, now.strftime("%Y-%m-%d") + ".json"),
              "w", encoding="utf-8") as fh:
        json.dump(snapshot, fh, ensure_ascii=False, indent=1)
    print("OK", png_path, len(png), "bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
