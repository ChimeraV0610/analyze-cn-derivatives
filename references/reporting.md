# Deterministic Daily Report Rendering

Use `scripts/render_daily_report.py` after market ingestion, news acquisition, agent sentiment analysis, and forecast writeback. The script reads SQLite plus optional sentiment summary JSON and writes a Markdown report without calling a model.

Typical run:

```bash
python scripts/render_daily_report.py --date 20260624 --db work/commodity-derivatives-20260624.db --sentiment-json outputs/agent-sentiment-summary-20260624.json --baseline-brief outputs/yfinance-baseline-brief-20260624.txt --out outputs/commodity-derivatives-daily-20260624.md
```

Report rules:

- Put `观点速览` before coverage and tables.
- Start every key-view bullet with a short bold conclusion, for example `**油气能源偏空：**`, then give the detailed analysis in normal text.
- Use stored `price_forecast`, `sentiment_result`, `news_raw`, `options_daily`, and `universe_snapshot` rows as the source of truth.
- Prefer non-baseline agent forecasts when they exist; fall back to `baseline-yfinance-local-v1`.
- Label ETF/ETN option chains as proxies and never rename them as exchange-native commodity options.
- Keep limitations explicit: yfinance coverage, missing MCP tools, stale market dates, unavailable news, or absent option chains.

The host agent may add a short final note after rendering, but it should not manually rewrite the whole report unless the user asks for an editorial version.
