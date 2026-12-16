#!/usr/bin/env python3
"""Render the Crema dashboard (v5 design) from a JSON input file.

Usage:
    python3 make_dashboard_daily.py input.json [output.png]
    (default output: ~/workspace/crema-dashboard/dashboard-daily.png)

JSON schema:
{
  "date": "2026년 12월 16일",          // date text shown in the header
  "weekday": "수요일",
  "cities": [                          // exactly 2, shown side by side
    {"name": "창원", "temp": "11°", "condition": "소나기",
     "high": "11°", "low": "6°",
     "note1": "18시 비 강해지고", "note2": "23시에 가장 많이 와요"},
    {"name": "거제", ...}
  ],
  "main_news": "이 대통령, 19일 마이애미서 트럼프와 정상회담",
  "headlines": ["...", "..."],         // 2 more headlines
  "fx": {
    "usd":    {"value": 1335.7, "change": 14.2},   // 원·달러 (1달러)
    "jpy100": {"value": 825.6,  "change": 9.0},    // 원·엔 (100엔)
    "base_date": "12월 16일",          // 발표 기준일 (표시용)
    "is_today": true                   // false면 경제 블록에 기준일 표시
  },
  "quote": {"text": "...", "attribution": "— 저자, 「작품」(연도)"}
}

Notes:
- Same layout/fonts as make_dashboard_v5.py. No schedule line, no
  footer/source line. Quote small at the very bottom with attribution.
- Weather icon is picked from the condition text: 천둥/번개, 눈,
  비/소나기, 약간 흐림/구름 조금, 흐림/구름, 맑음/햇빛.
- Long headlines wrap and are truncated with … so they never overlap
  the quote block.
"""
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

def _font(*names):
    for base in ("/usr/share/fonts/opentype/noto", "/usr/share/fonts/truetype/noto",
                 "/usr/share/fonts/noto", "/usr/share/fonts"):
        for name in names:
            path = os.path.join(base, name)
            if os.path.exists(path):
                return path
    return names[0]


SANS = _font("NotoSansCJK-Regular.ttc", "NotoSansCJKkr-Regular.otf")
SANS_B = _font("NotoSansCJK-Bold.ttc", "NotoSansCJKkr-Bold.otf")
SERIF_B = _font("NotoSerifCJK-Bold.ttc", "NotoSerifCJKkr-Bold.otf")


def f(path, size):
    return ImageFont.truetype(path, size)


W, H = 1080, 1440
img = Image.new("L", (W, H), 255)
d = ImageDraw.Draw(img)


def center(y, text, font, fill=0):
    b = d.textbbox((0, 0), text, font=font)
    d.text(((W - (b[2] - b[0])) // 2, y), text, font=font, fill=fill)


def c_at(cx, y, text, font, fill=0):
    b = d.textbbox((0, 0), text, font=font)
    d.text((cx - (b[2] - b[0]) // 2, y), text, font=font, fill=fill)


def wrap(text, font, max_width, max_lines):
    """Greedy char wrap (Korean-friendly); truncate last line with …."""
    lines, cur = [], ""
    for ch in text:
        if d.textlength(cur + ch, font=font) <= max_width:
            cur += ch
        else:
            lines.append(cur)
            cur = ch
            if len(lines) == max_lines:
                break
    else:
        if cur:
            lines.append(cur)
        return lines[:max_lines]
    # overflowed: mark truncation on the last kept line
    if lines:
        last = lines[-1]
        while last and d.textlength(last + "…", font=font) > max_width:
            last = last[:-1]
        lines[-1] = last + "…"
    return lines


# ---------------- weather icons (same line style as v5 rain icon) ----
def cloud(cx, cy, scale=1.0):
    w, h = int(150 * scale), int(78 * scale)
    lw = max(3, int(6 * scale))
    d.ellipse([cx - w // 2, cy - h // 2, cx + w // 2, cy + h // 2],
              fill=255, outline=0, width=lw)
    d.ellipse([cx - int(70 * scale), cy - int(58 * scale),
               cx + int(25 * scale), cy + int(28 * scale)],
              fill=255, outline=0, width=lw)
    d.ellipse([cx - int(10 * scale), cy - int(68 * scale),
               cx + int(82 * scale), cy + int(28 * scale)],
              fill=255, outline=0, width=lw)
    d.rectangle([cx - w // 2 + 8, cy + int(8 * scale),
                 cx + w // 2 - 8, cy + h // 2 - 4], fill=255)
    d.line([cx - w // 2 + 4, cy + h // 2 - 2, cx + w // 2 - 4, cy + h // 2 - 2],
           fill=0, width=lw)


def sun(cx, cy, r=42, scale=1.0):
    lw = max(3, int(6 * scale))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=255, outline=0, width=lw)
    import math
    for deg in range(0, 360, 45):
        a = math.radians(deg)
        x1, y1 = cx + int((r + 14) * math.cos(a)), cy + int((r + 14) * math.sin(a))
        x2, y2 = cx + int((r + 34) * math.cos(a)), cy + int((r + 34) * math.sin(a))
        d.line([x1, y1, x2, y2], fill=0, width=lw)


def icon(condition, cx, cy, scale=0.9):
    c = condition or ""
    lw = max(3, int(7 * scale))
    if "천둥" in c or "번개" in c or "뇌우" in c:
        cloud(cx, cy - int(18 * scale), scale)
        bx, by = cx + int(6 * scale), cy + int(30 * scale)
        d.polygon([(bx + int(16 * scale), by),
                   (bx - int(18 * scale), by + int(52 * scale)),
                   (bx + int(2 * scale), by + int(52 * scale)),
                   (bx - int(14 * scale), by + int(96 * scale)),
                   (bx + int(30 * scale), by + int(40 * scale)),
                   (bx + int(8 * scale), by + int(40 * scale))],
                  fill=0)
    elif "눈" in c:
        cloud(cx, cy - int(18 * scale), scale)
        for dx in (-44, 0, 44):
            x, y = cx + int(dx * scale), cy + int(76 * scale)
            r = int(14 * scale)
            d.line([x - r, y, x + r, y], fill=0, width=lw)
            d.line([x, y - r, x, y + r], fill=0, width=lw)
            d.line([x - r, y - r, x + r, y + r], fill=0, width=lw)
            d.line([x - r, y + r, x + r, y - r], fill=0, width=lw)
    elif "비" in c or "소나기" in c:
        cloud(cx, cy, scale)
        for dx in (-52, -18, 18, 52):
            x, y = cx + int(dx * scale), cy + int(58 * scale)
            d.line([x, y, x - int(14 * scale), y + int(42 * scale)],
                   fill=0, width=lw)
    elif "약간" in c or "조금" in c or "부분" in c:
        sun(cx - int(40 * scale), cy - int(24 * scale), r=int(30 * scale), scale=scale)
        cloud(cx + int(28 * scale), cy + int(30 * scale), scale * 0.82)
    elif "흐림" in c or "구름" in c or "안개" in c:
        cloud(cx, cy - int(14 * scale), scale)
        for dy in (52, 82):
            yy = cy + int(dy * scale)
            d.line([cx - int(52 * scale), yy, cx + int(52 * scale), yy],
                   fill=0, width=lw)
    else:  # 맑음 / 햇빛 / default
        sun(cx, cy + int(6 * scale), r=int(46 * scale), scale=scale)


# ---------------- render ---------------------------------------------
def render(data, out_path):
    global img, d
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    d.rectangle([28, 28, W - 29, H - 29], outline=0, width=4)
    d.rectangle([44, 44, W - 45, H - 45], outline=0, width=1)

    center(76, "%s %s" % (data["date"], data["weekday"]), f(SANS_B, 58))
    d.line([90, 166, W - 90, 166], fill=0, width=3)

    for i, city in enumerate(data["cities"][:2]):
        cx = 305 if i == 0 else 775
        c_at(cx, 198, city["name"], f(SANS_B, 54))
        icon(city.get("condition", ""), cx - 100, 345, 0.9)
        d.text((cx + 5, 272), str(city["temp"]), font=f(SANS_B, 112), fill=0)
        c_at(cx, 428, city.get("condition", ""), f(SANS_B, 44))
        c_at(cx, 492, "최고 %s · 최저 %s" % (city["high"], city["low"]),
             f(SANS, 35), 70)
        if city.get("note1"):
            c_at(cx, 552, city["note1"], f(SANS_B, 36))
        if city.get("note2"):
            c_at(cx, 602, city["note2"], f(SANS_B, 36))
    d.line([W // 2, 210, W // 2, 650], fill=100, width=2)
    d.line([90, 676, W - 90, 676], fill=0, width=3)

    qy = H - 238  # quote block top rule (same as v5)

    y = 696
    d.text((90, y), "오늘의 브리핑", font=f(SANS_B, 44), fill=0)
    y += 64
    d.text((90, y), "주요", font=f(SANS_B, 36), fill=0)
    for line in wrap(data["main_news"], f(SANS, 40), 785, 2):
        d.text((205, y), line, font=f(SANS, 40), fill=0)
        y += 50
    y += 12

    fx = data["fx"]

    def fx_line(label, item):
        v, ch = item["value"], item["change"]
        return "%s %s원 %s원" % (label, format(v, ",.1f"), format(ch, "+,.1f"))

    d.text((90, y), "경제", font=f(SANS_B, 36), fill=0)
    d.text((205, y), fx_line("원·달러(1달러)", fx["usd"]),
           font=f(SANS_B, 38), fill=0)
    y += 50
    d.text((205, y), fx_line("원·엔(100엔)", fx["jpy100"]),
           font=f(SANS_B, 38), fill=0)
    y += 50
    d.text((205, y), "%s %s 기준 · 전일 대비" % (fx.get("base_date", ""),
           fx.get("source", "하나은행 고시")), font=f(SANS, 30), fill=70)
    y += 44
    stock = data.get("stock")
    if stock:
        d.text((205, y), "%s $%s · 전일 대비 %+.2f%% · 미국 %s 종가" % (
            stock["name"], format(stock["close"], ",.2f"),
            stock["change_pct"], stock["date"]), font=f(SANS_B, 30), fill=0)
        y += 48
    y += 10

    # headlines: fit whatever lines remain above the quote block
    headlines = [h for h in data.get("headlines", []) if h][:2]
    line_h, gap = 46, 14
    for idx, h in enumerate(headlines):
        remaining = qy - 16 - y
        # reserve at least one line for each later headline
        reserve = (len(headlines) - idx - 1) * (line_h + gap)
        max_lines = max(1, min(2, int((remaining - reserve) // line_h)))
        d.text((90, y), "·", font=f(SANS_B, 36), fill=0)
        for line in wrap(h, f(SANS, 34), 850, max_lines):
            d.text((140, y), line, font=f(SANS, 34), fill=0)
            y += line_h
        y += gap

    d.line([90, qy, W - 90, qy], fill=100, width=2)
    center(qy + 24, "오늘의 한 문장", f(SANS_B, 28), 100)
    q = data["quote"]
    qlines = wrap(q["text"], f(SERIF_B, 34), 900, 2)
    qy2 = qy + 68
    for line in qlines:
        center(qy2, line, f(SERIF_B, 34))
        qy2 += 44
    center(qy + 112 if len(qlines) == 1 else qy2 + 2,
           q["attribution"], f(SANS, 28), 70)
    if data.get("generated"):
        center(H - 78, data["generated"], f(SANS, 23), 110)

    img.save(out_path)
    return out_path


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    with open(argv[1], encoding="utf-8") as fh:
        data = json.load(fh)
    out = argv[2] if len(argv) > 2 else os.path.expanduser(
        "~/workspace/crema-dashboard/dashboard-daily.png")
    print(render(data, out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
