#!/usr/bin/env python3
"""Tests: Open-Meteo parsing (fixture + live), FX/RSS live, quote, render.

Run: python3 tests/test_generate.py
"""
import json
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import generate as g


def make_fixture(today):
    hours = list(range(24))
    codes = [3] * 15 + [61, 61, 63, 65, 61, 3, 3, 3, 3]
    probs = [20] * 15 + [70, 80, 90, 95, 60, 30, 20, 20, 20]
    mms = [0.0] * 15 + [0.4, 1.0, 2.5, 5.0, 0.6, 0, 0, 0, 0]
    temps = [6, 6, 5, 5, 5, 6, 8, 9, 10, 11, 12, 13, 13, 12, 11, 11, 10, 10, 9, 9, 8, 8, 8, 7]
    return {
        "current": {"time": today + "T06:30", "temperature_2m": 8.2, "weather_code": 3},
        "hourly": {
            "time": ["%sT%02d:00" % (today, h) for h in hours],
            "temperature_2m": temps,
            "weather_code": codes,
            "precipitation_probability": probs,
            "precipitation": mms,
        },
        "daily": {"time": [today], "temperature_2m_max": [13.4],
                  "temperature_2m_min": [5.6], "weather_code": [61]},
    }


def main():
    now = datetime.now(g.KST).replace(hour=6, minute=40)
    fixture = make_fixture(now.strftime("%Y-%m-%d"))
    fixture_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "openmeteo_fixture.json")
    with open(fixture_path, "w", encoding="utf-8") as fh:
        json.dump(fixture, fh, ensure_ascii=False)

    city, hourly = g.city_weather("창원", fixture, now)
    print("fixture city:", city)
    assert city["note1"] == "15~16시부터 비 전망", city
    assert city["note2"] == "18~19시 비 가장 강할 전망", city
    assert city["high"] == "13°" and city["low"] == "6°" and city["temp"] == "8°"
    assert len(hourly) == 24

    for name, lat, lon in g.CITIES:
        live_city, _ = g.city_weather(name, g.fetch_weather(lat, lon), now)
        print("live", name, live_city)

    fx = g.fetch_fx(now)
    print("fx:", fx)
    assert fx["usd"]["value"] > 500 and fx["jpy100"]["value"] > 100

    main_news, headlines = g.fetch_news()
    print("news:", main_news, "/", headlines)
    assert main_news and len(headlines) == 2

    q = g.pick_quote(now)
    assert q["text"] and q["attribution"]
    print("quote:", q)

    data, _ = g.build(now, fixture=fixture_path)
    assert "weather_source" not in data  # no source line on the image
    import make_dashboard_daily
    out = os.path.join(g.ROOT, "tests", "sample-render.png")
    make_dashboard_daily.render(data, out)
    print("rendered", out, os.path.getsize(out), "bytes")
    print("ALL TESTS PASSED")


if __name__ == "__main__":
    main()
