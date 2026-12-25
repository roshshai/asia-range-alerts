"""
Asia-Range London Breakout alerts -> Telegram.

Strategy (backtested 1 year gold, fees included: 200 trades, 43.5% wins,
+34.8R, PF 1.30, positive in both halves):
  Asia range = high/low 05:30-11:30 IST on 15m candles.
  Entry window 11:30-17:30 IST: 15m candle CLOSES above Asia high -> BUY,
  closes below Asia low -> SELL. First breakout only, one trade per day.
  Stop = 4 x ATR(14) on 15m. Target = 3 x stop distance. Max hold 24h.

Data: Binance public klines XAUUSDT (no API key needed).
Secrets (GitHub repo Settings -> Secrets -> Actions):
  TELEGRAM_TOKEN, TELEGRAM_CHAT_ID
Optional vars: RISK_USD (default 200), ACCOUNT_USD (default 50000)

Educational tool only. Not financial advice.
"""
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
STATE_FILE = "asia_state.json"
RISK_USD = float(os.environ.get("RISK_USD", "200"))


def fetch_klines(limit=300):
    # OKX public candles (Binance returns HTTP 451 from GitHub's US runners)
    url = ("https://www.okx.com/api/v5/market/candles?"
           + urllib.parse.urlencode({"instId": "XAU-USDT-SWAP",
                                     "bar": "15m", "limit": limit}))
    req = urllib.request.Request(url, headers={"User-Agent": "asia-range-alerts"})
    with urllib.request.urlopen(req, timeout=30) as r:
        rows = json.load(r)["data"]
    bars = []
    for row in reversed(rows):  # OKX returns newest first
        bars.append({
            "t": datetime.fromtimestamp(int(row[0]) / 1000, tz=timezone.utc),
            "o": float(row[1]), "h": float(row[2]),
            "l": float(row[3]), "c": float(row[4]),
        })
    return bars


def atr(bars, n=14):
    trs = []
    for i in range(1, len(bars)):
        h, l, pc = bars[i]["h"], bars[i]["l"], bars[i - 1]["c"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    if len(trs) < n:
        return None
    a = sum(trs[:n]) / n
    for tr in trs[n:]:
        a = (a * (n - 1) + tr) / n
    return a


def send_telegram(text):
    token = os.environ.get("TELEGRAM_TOKEN")
    chat = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        print("[dry-run, no Telegram secrets]\n" + text)
        return False
    data = urllib.parse.urlencode(
        {"chat_id": chat, "text": text, "parse_mode": "HTML"}).encode()
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage", data=data)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r).get("ok", False)


def load_state():
    try:
        return json.load(open(STATE_FILE))
    except Exception:
        return {}


def save_state(state):
    json.dump(state, open(STATE_FILE, "w"), indent=2)


def main():
    now_ist = datetime.now(IST)
    today = now_ist.strftime("%Y-%m-%d")
    state = load_state()
    if state.get("last_alert_date") == today:
        print("Already alerted today, skipping.")
        return
    # Gold market closed on Christmas and New Year
    if (now_ist.month, now_ist.day) in ((12, 25), (1, 1)):
        print(f"Gold market closed today ({today}, holiday), skipping.")
        return
    # Only check during London entry window 11:30-17:30 IST, Mon-Fri
    minutes = now_ist.hour * 60 + now_ist.minute
    if now_ist.weekday() >= 5 or not (690 <= minutes < 1050):
        print(f"Outside entry window ({now_ist:%H:%M} IST), skipping.")
        return

    bars = fetch_klines()
    # Closed bars only: drop the still-forming last bar
    bars = [b for b in bars if b["t"] + timedelta(minutes=15) <= datetime.now(timezone.utc)]
    if len(bars) < 60:
        print("Not enough bars", file=sys.stderr)
        return

    def ist_minutes(b):
        t = b["t"].astimezone(IST)
        return t.strftime("%Y-%m-%d"), t.hour * 60 + t.minute

    asia = [b for b in bars if ist_minutes(b)[0] == today and 330 <= ist_minutes(b)[1] < 690]
    if len(asia) < 20:
        print("Asia range incomplete, skipping.")
        return
    asia_high = max(b["h"] for b in asia)
    asia_low = min(b["l"] for b in asia)

    last = bars[-1]
    prev = bars[-2]
    direction = None
    if prev["c"] <= asia_high < last["c"]:
        direction = "BUY"
    elif prev["c"] >= asia_low > last["c"]:
        direction = "SELL"
    if not direction:
        print(f"No breakout. Asia {asia_low:.2f}-{asia_high:.2f}, last close {last['c']:.2f}")
        return

    a = atr(bars)
    entry = last["c"]
    stop_dist = 4 * a
    if direction == "BUY":
        sl, tp = entry - stop_dist, entry + 3 * stop_dist
    else:
        sl, tp = entry + stop_dist, entry - 3 * stop_dist
    lot = RISK_USD / (stop_dist * 100)  # gold 1 lot = 100 oz
    lot = int(lot * 100) / 100  # round down to 0.01

    msg = (
        f"{'🟢' if direction == 'BUY' else '🔴'} <b>ASIA BREAKOUT {direction} — GOLD</b>\n"
        f"Time: {now_ist:%d %b %H:%M} IST\n"
        f"Asia range: {asia_low:.2f} – {asia_high:.2f}\n"
        f"Entry ~ {entry:.2f}\n"
        f"Stop-loss: {sl:.2f} ({stop_dist:.2f} $)\n"
        f"Target (1:3): {tp:.2f}\n"
        f"Lot for ${RISK_USD:.0f} risk: {lot:.2f}\n"
        f"Max hold 24h. One trade today — no re-entry.\n"
        f"<i>Backtest: PF 1.30, +34.8R/yr. Not financial advice.</i>"
    )
    if send_telegram(msg):
        state["last_alert_date"] = today
        state["last_alert"] = msg
        save_state(state)
        print("Alert sent.")
    else:
        print("Alert not sent (dry-run or failure); state not saved.")


if __name__ == "__main__":
    main()
