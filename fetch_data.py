import csv
import io
import json
from datetime import datetime, timedelta, timezone
import requests
import yfinance as yf

import math

def clean_val(v):
    if v is None:
        return None
    try:
        f = float(v)
        if math.isnan(f) or math.isinf(f):
            return None
        return round(f, 2)
    except (TypeError, ValueError):
        return None

BASE_CSV = "https://docs.google.com/spreadsheets/d/e/2PACX-1vSuzvY7v0N7s0kYD060c3rSiz4J2LIqZH6vX7jL8a7VZyXMyDZs8zngbqxlBrJmF697VvZUp_1sLmep/pub"

SHEET_URLS = {
    "config": f"{BASE_CSV}?gid=0&single=true&output=csv",
    "stocks": f"{BASE_CSV}?gid=1&single=true&output=csv",
    "collectibles": f"{BASE_CSV}?gid=2&single=true&output=csv",
}

SGT = timezone(timedelta(hours=8))


def fetch_csv_rows(url):
    res = requests.get(url, timeout=15)
    res.raise_for_status()
    return list(csv.DictReader(io.StringIO(res.text)))


def parse_number(value, default=0.0):
    if value is None:
        return default
    cleaned = str(value).replace(",", "").replace("$", "").replace("S", "").strip()
    if cleaned in ("", "-"):
        return default
    try:
        return float(cleaned)
    except ValueError:
        return default


def load_from_google_sheet():
    goldheart_rate = 225.00
    tickers = []
    collectibles = []

    # 1. Config tab
    try:
        for row in fetch_csv_rows(SHEET_URLS["config"]):
            key = (row.get("Key") or "").strip().lower()
            if key == "goldheart_board_rate_sgd":
                goldheart_rate = parse_number(row.get("Value"), default=225.00)
    except Exception as e:
        print(f"[!] Config CSV error: {e}")

    # 2. Stocks tab
    try:
        for row in fetch_csv_rows(SHEET_URLS["stocks"]):
            ticker = (row.get("Ticker") or "").strip().upper()
            if ticker:
                tickers.append(ticker)
    except Exception as e:
        print(f"[!] Stocks CSV error: {e}")

    if not tickers:
        tickers = ["NVDA", "AAPL", "AMAT"]

    # 3. Collectibles tab
    try:
        for row in fetch_csv_rows(SHEET_URLS["collectibles"]):
            name = (row.get("Name") or "").strip()
            if not name:
                continue
            collectibles.append({
                "name": name,
                "grade": (row.get("Grade") or "").strip(),
                "target_buy_sgd": parse_number(row.get("Target Buy (SGD)"), 0.0),
                "last_comp_sgd": parse_number(row.get("Last Comp (SGD)"), 0.0),
                "image": (row.get("Image Path") or "").strip(),
                "url": (row.get("Listing URL") or "").strip(),
            })
    except Exception as e:
        print(f"[!] Collectibles CSV error: {e}")

    return tickers, collectibles, goldheart_rate


def get_live_quote(ticker):
    t = yf.Ticker(ticker)
    hist = t.history(period="5d")
    if hist.empty:
        return None
    price = float(hist["Close"].iloc[-1])
    prev = float(hist["Close"].iloc[0]) if len(hist) > 1 else price
    change_pct = ((price - prev) / prev * 100) if prev else 0.0
    return {"ticker": ticker, "price": round(price, 2), "change_pct": round(change_pct, 2)}


def get_gold_usd_per_oz():
    try:
        res = requests.get("https://api.metalcharts.org/v1/gold", timeout=10)
        res.raise_for_status()
        payload = res.json()
        if "price" in payload:
            return float(payload["price"])
        if "data" in payload and "XAU" in payload["data"]:
            return float(payload["data"]["XAU"]["price"])
    except Exception as e:
        print(f"[!] Gold API error: {e}")
    return 0.0


def fetch_market_data():
    print("[+] Reading JL Market Watch Control Panel (Google Sheets)...")
    tickers, collectibles, goldheart_rate = load_from_google_sheet()

    print("[+] Fetching USD/SGD & XAU/USD...")
    usd_sgd_data = get_live_quote("SGD=X")
    usd_sgd = clean_val(usd_sgd_data.get("price")) if usd_sgd_data else 1.35
    if usd_sgd is None:
        usd_sgd = 1.35

    gold_oz_usd = get_gold_usd_per_oz()
    spot_sgd_per_g = round((gold_oz_usd * usd_sgd) / 31.1035, 2) if gold_oz_usd else 0.0

    print(f"[+] Fetching {len(tickers)} tickers: {', '.join(tickers)}...")
    raw_equities = [q for t in tickers if (q := get_live_quote(t))]
    equities = [
        {
            "ticker": q["ticker"],
            "price": clean_val(q.get("price")),
            "change_pct": clean_val(q.get("change_pct")),
        }
        for q in raw_equities
    ]

    now_sgt = datetime.now(SGT).strftime("%Y-%m-%d %H:%M:%S SGT")

    data = {
        "last_updated": now_sgt,
        "gold": {
            "usd_sgd": usd_sgd,
            "xau_usd_per_oz": round(gold_oz_usd, 2),
            "spot_sgd_per_g": spot_sgd_per_g,
            "goldheart_board_sgd_per_g": goldheart_rate,
            "ten_g_ring_melt_sgd": round(spot_sgd_per_g * 10, 2),
        },
        "equities": equities,
        "collectibles": collectibles,
    }

    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, allow_nan=False)
    print(f"[+] Done! Saved data.json (Gold: S${spot_sgd_per_g}/g | {len(equities)} stocks | {len(collectibles)} collectibles)")


if __name__ == "__main__":
    fetch_market_data()
