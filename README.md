# Asia-Range London Breakout — Telegram Alerts

Gold breakout alerts to Telegram, running free on GitHub Actions,
triggered reliably by cron-job.org (same pattern as ema-alerts).

## Strategy
- Asia range: high/low 05:30–11:30 IST (15m candles)
- Entry window 11:30–17:30 IST: 15m close above Asia high = BUY,
  close below Asia low = SELL. First breakout only, one alert per day.
- Stop = 4 × ATR(14), Target = 1:3, max hold 24h.
- Backtest (1 year, fees included): 200 trades, 43.5% wins, +34.8R, PF 1.30.

Data: Binance public XAUUSDT klines — no API key needed.
No pip packages needed (pure Python standard library).

## Setup
1. Create a new GitHub repo (e.g. `asia-range-alerts`) and push these files.
2. Repo → Settings → Secrets and variables → Actions → add secrets:
   - `TELEGRAM_TOKEN` — from @BotFather
   - `TELEGRAM_CHAT_ID` — your chat id (message @userinfobot)
   - Optional variable `RISK_USD` (default 200) for lot-size calculation.
3. Actions tab → enable workflows → run "Asia Range Breakout alerts"
   manually once to test.
4. cron-job.org → create cronjob every 5 minutes calling:
   - URL: `https://api.github.com/repos/<user>/asia-range-alerts/actions/workflows/asia-alerts.yml/dispatches`
   - Method: POST, body: `{"ref":"main"}`
   - Headers: `Authorization: Bearer <GitHub fine-grained PAT with Actions: write>`,
     `Accept: application/vnd.github+json`
   The workflow also has a `*/5` GitHub schedule as backup.

## Notes
- Script only alerts inside 11:30–17:30 IST Mon–Fri and once per day
  (state saved in `asia_state.json`, committed back by the workflow).
- Skip CPI/FOMC/NFP days manually — the alert does not check news.
- Educational tool only. Not financial advice.
