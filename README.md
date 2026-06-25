# analyze-cn-derivatives

Codex skill for daily commodity derivatives research using yfinance market and option data, Jin10 MCP news/calendar data, host-agent sentiment analysis, SQLite persistence, and deterministic Markdown reports.

## What It Does

- Fetches yfinance commodity futures and ETF/ETN proxy prices.
- Fetches available yfinance option chains, mainly ETF/ETN proxy options.
- Prefers Jin10 MCP for flash/news/calendar inputs.
- Falls back or supplements with yfinance ticker news where needed.
- Uses `AI_SENTIMENT_PROVIDER=agent` by default, so the host agent performs sentiment reasoning without calling an external model API.
- Stores normalized point-in-time data in SQLite.
- Renders a Markdown daily report with key views first, followed by coverage, sentiment aggregation, direction forecast, option observations, data-source labels, and data-quality limits.

## Repository Layout

```text
SKILL.md
agents/
references/
scripts/
  run_yfinance_daily.py
  render_daily_report.py
  agent_sentiment_pipeline.py
  run_daily_agent_report.ps1
```

## Quick Local Run

```powershell
.\scripts\run_daily_agent_report.ps1 -Date 20260625 -Cutoff '2026-06-25T15:30:00+08:00'
```

The first phase ingests yfinance data and creates pending sentiment files. The host agent then fills structured sentiment results. Re-run with `-SkipYfinance -SentimentResults <filled-results.json>` to update forecasts and render the report.

## Safety Notes

- Do not commit API keys, MCP tokens, `.env` files, SQLite databases, raw market/news payloads, or generated reports.
- yfinance symbols are global futures or ETF/ETN proxies, not Chinese exchange-native contracts.
- ETF option chains such as `GLD`, `SLV`, `USO`, `UNG`, and `DBA` are proxy option chains.
- Agent-native sentiment does not call OpenAI API, Claude API, or any other external model API.
