import json
import os
from datetime import datetime
import requests
import yfinance as yf


def parse_watchlist(path="watchlist.txt"):
    tickers = []
    collectibles = []
    goldheart_rate = 225.00
    section = None

    if not os.path.exists(path):
        print(f"[!] {path} not found, using defaults.")
        return ["NVDA", "AAPL", "AMAT"], [], goldheart_rate

    with open(path, "r", encoding="utf-8") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line:
                continue
            if line.startswith("# ==="):
                upper = line.upper()
                if "STOCK TICKERS" in upper:
                    section = "STOCKS"
                elif "COLLECTIBLES" in upper:
                    section = "COLLECTIBLES"
                elif "GOLD" in upper:
                    section = "GOLD"
                else:
                    section = None
                continue
            if line.startswith("#"):
                continue

            if section == "STOCKS":
                tickers.append(line.upper())
            elif section == "COLLECTIBLES" and "|" in line:
                parts = [p.strip() for p in line.split("|")]
                if len(parts) >= 4:
                    target = float(parts[2]) if parts[2] not in ("", "-") else 0.0
                    comp = float(parts[3]) if parts[3] not in ("", "-") else 0.0
                    image = parts[4] if len(parts) >= 5 else ""
                    collectibles.append({
                        "name": parts[0],
                        "grade": parts[1],
                        "target_buy_sgd": target,
                        "last_comp_sgd": comp,
                        "image": image,
                    })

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
    print("[+] Reading watchlist.txt...")
    tickers, collectibles, goldheart_rate = parse_watchlist("watchlist.txt")

    print("[+] Fetching USD/SGD & XAU/USD...")
    usd_sgd_data = get_live_quote("SGD=X")
    usd_sgd = usd_sgd_data["price"] if usd_sgd_data else 1.35

    gold_oz_usd = get_gold_usd_per_oz()
    spot_sgd_per_g = round((gold_oz_usd * usd_sgd) / 31.1035, 2) if gold_oz_usd else 0.0

    print(f"[+] Fetching {len(tickers)} tickers: {', '.join(tickers)}...")
    equities = [q for t in tickers if (q := get_live_quote(t))]

    data = {
        "last_updated": datetime.now().isoformat(),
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
        json.dump(data, f, indent=2)
    print(f"[+] Done! Saved data.json (Gold: S${spot_sgd_per_g}/g | {len(equities)} stocks | {len(collectibles)} collectibles)")


if __name__ == "__main__":
    fetch_market_data()