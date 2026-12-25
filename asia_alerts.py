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


def fetch_klines(limit=300, bar="15m"):
    # OKX public candles (Binance returns HTTP 451 from GitHub's US runners)
    url = ("https://www.okx.com/api/v5/market/candles?"
           + urllib.parse.urlencode({"instId": "XAU-USDT-SWAP",
                                     "bar": bar, "limit": limit}))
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


def check_double_top_bottom(state, now_ist):
    """1H double top/bottom neckline break (backtest: 81 trades, 45.7% wins,
    +16.9R, PF 1.36, RR2, positive both halves)."""
    bars = fetch_klines(limit=300, bar="1H")
    bars = [b for b in bars if b["t"] + timedelta(hours=1) <= datetime.now(timezone.utc)]
    if len(bars) < 60:
        return
    a = atr(bars)
    i = len(bars) - 1
    seg = bars[i-30:i]
    tops = sorted((b["h"] for b in seg), reverse=True)[:2]
    bots = sorted(b["l"] for b in seg)[:2]
    neck_h = min(b["l"] for b in seg[-15:])
    neck_l = max(b["h"] for b in seg[-15:])
    last, prev = bars[i], bars[i-1]
    direction = sl = pattern = None
    if tops[0] - tops[1] < 0.3 * a and last["c"] < neck_h <= prev["c"]:
        direction, sl, pattern = "SELL", tops[0], "DOUBLE TOP"
    elif bots[1] - bots[0] < 0.3 * a and last["c"] > neck_l >= prev["c"]:
        direction, sl, pattern = "BUY", bots[0], "DOUBLE BOTTOM"
    if not direction:
        print(f"No double top/bottom. Last 1H close {last['c']:.2f}")
        return
    sig_key = f"{pattern}-{last['t'].isoformat()}"
    if state.get("last_dt_signal") == sig_key:
        print("Double top/bottom already alerted for this bar.")
        return
    entry = last["c"]
    stop_dist = abs(entry - sl)
    if stop_dist <= 0 or stop_dist > 5 * a:
        print("Double top/bottom stop too wide, skipping.")
        return
    tp = entry + (2 * stop_dist if direction == "BUY" else -2 * stop_dist)
    lot = int(RISK_USD / (stop_dist * 100) * 100) / 100
    msg = (
        f"{'🟢' if direction == 'BUY' else '🔴'} <b>{pattern} {direction} — GOLD (1H)</b>\n"
        f"Time: {now_ist:%d %b %H:%M} IST\n"
        f"Neckline break confirmed on 1H close.\n"
        f"Entry ~ {entry:.2f}\n"
        f"Stop-loss: {sl:.2f} ({stop_dist:.2f} $)\n"
        f"Target (1:2): {tp:.2f}\n"
        f"Lot for ${RISK_USD:.0f} risk: {lot:.2f}\n"
        f"Paper-trade candidate — not proven live.\n"
        f"<i>Backtest: PF 1.36, +16.9R/yr. Not financial advice.</i>"
    )
    if send_telegram(msg):
        state["last_dt_signal"] = sig_key
        save_state(state)
        print("Double top/bottom alert sent.")


def main():
    now_ist = datetime.now(IST)
    today = now_ist.strftime("%Y-%m-%d")
    state = load_state()
    # Gold market closed on Christmas and New Year
    if (now_ist.month, now_ist.day) in ((12, 25), (1, 1)):
        print(f"Gold market closed today ({today}, holiday), skipping.")
        return
    if now_ist.weekday() >= 5:
        print("Weekend, skipping.")
        return
    # Double top/bottom check runs all day Mon-Fri (1H pattern)
    try:
        check_double_top_bottom(state, now_ist)
    except Exception as e:
        print("Double top/bottom check failed:", e, file=sys.stderr)
    if state.get("last_alert_date") == today:
        print("Asia breakout already alerted today, skipping.")
        return
    # Asia breakout only during London entry window 11:30-17:30 IST
    minutes = now_ist.hour * 60 + now_ist.minute
    if not (690 <= minutes < 1050):
        print(f"Outside Asia entry window ({now_ist:%H:%M} IST), skipping.")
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
