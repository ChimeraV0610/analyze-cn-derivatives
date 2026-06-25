# Daily Agent Workflow

Run this workflow inside the host agent or its native automation surface:

1. Resolve the Shanghai trading date and analysis cutoff.
2. Set sentiment mode to `agent` unless the user explicitly asks for unattended Python execution.
3. Inspect connected yfinance, database, news, automation, and messaging tools.
4. If MCP tools are unavailable and the user wants a local run or test, use `scripts/run_yfinance_daily.py` for ingestion and baseline forecasts.
5. Fetch or query futures, configured proxies, options, and news.
6. If Jin10 MCP is available, automatically fetch flash/news/calendar data before sentiment analysis. If missing, report `missing: Jin10 MCP` and fall back to yfinance ticker news when available.
7. Persist raw payloads and normalized rows through database tools or the local SQLite workflow.
8. Validate freshness, duplicates, OHLC consistency, liquidity, and option mappings.
9. Rank a target universe of up to 100 yfinance-available commodity futures or configured proxies and select active listed options.
10. Deduplicate and map news to all affected products.
11. In `agent` mode, call `get_pending_sentiment_batch`, perform host-model sentiment analysis, then call `submit_sentiment_results`.
12. Produce forecasts using stored sentiment and market context.
13. Render the Markdown daily report with `scripts/render_daily_report.py` from SQLite and optional agent sentiment JSON.
14. Persist model outputs and deliver through authorized messaging tools.

Do not request an LLM API key, call external model endpoints, launch local services, or register operating-system tasks during agent-native runs. API and local model services are only optional backends for unattended Python mode. If local yfinance dependencies are missing, report the missing dependency before installing anything.

Report unavailable tools, stale feeds, universe shortfalls, and delivery failures. A partial but truthful result is preferable to fabricated coverage.

Daily report sections:

- Key views first: concise bold conclusion followed by a more detailed explanation.
- Main themes by product group, using stored sentiment and forecast data.
- Coverage summary: futures count, option underlyings, news count, cutoff, missing tools.
- Top bullish and bearish sentiment movers.
- Forecast table with direction probability, confidence, and key rationale.
- Option activity observations and proxy labels.
- Data-quality warnings and delivery status.

Prefer deterministic report rendering over manual report writing. Use the host model for sentiment, mapping, and interpretation; use scripts for parsing SQLite/JSON, ranking rows, formatting tables, and enforcing report structure.
