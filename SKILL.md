---
name: analyze-cn-derivatives
description: Analyze daily commodity futures, active listed or proxy options, Jin10/yfinance-linked news, agent-native AI sentiment, and price direction using yfinance, Jin10 MCP, database/MCP tools, and the host agent's own model by default. Use when Codex, Claude Code, or another coding agent needs to run a daily derivatives workflow, rank up to 100 liquid yfinance-available commodity futures or configured proxies, fetch option chains, read Jin10 flash/news/calendar data, read pending sentiment batches through MCP, write structured sentiment results back through MCP, store point-in-time market/news/sentiment data in SQLite or a connected database, produce research forecasts or daily briefs, query stored results, or communicate through Feishu, DingTalk, WeCom, WeChat-compatible, or other connected messaging tools.
---

# Analyze Commodity Derivatives

Use yfinance as the market/options source. Prefer Jin10 MCP as the news, flash, and economic-calendar source when available; use yfinance ticker news as a fallback or supplement. Default to `AI_SENTIMENT_PROVIDER=agent`: use the host agent's model for reasoning, news-product mapping, sentiment analysis, and forecast narrative. Do not request a separate LLM API key or call an external model endpoint when running inside Codex, Claude Code, or another agent with native model capability.

Support three sentiment modes:

- `agent`: Codex, Claude Code, or another host agent reads MCP/database context, performs sentiment analysis itself, and writes structured results back. This is the default.
- `api`: an unattended Python scheduler calls an external model API only when no host agent is present.
- `local`: an unattended Python scheduler calls a local model service such as Ollama only when no host agent is present.

## Select Tools

1. Inspect the tools and MCP servers available in the current session.
2. Prefer MCP tools that expose `get_pending_sentiment_batch` and `submit_sentiment_results` for the agent-native sentiment loop.
3. Prefer Jin10 MCP tools for flash/news/calendar: `list_flash`, `search_flash`, `list_news`, `search_news`, `get_news`, and `list_calendar`.
4. Prefer an existing yfinance-capable connector or finance MCP for futures prices and option chains when available.
5. If no yfinance MCP exists but local Python with `yfinance` is available, run `scripts/run_yfinance_daily.py` to fetch data, write SQLite/raw JSON, and create a brief. Treat this as ingestion and baseline forecasting, not host-model sentiment.
6. Prefer an existing database MCP for production persistence. Use the script's SQLite database for local runs, smoke tests, and portable research history.
7. Prefer connected Feishu, DingTalk, WeCom, WeChat-compatible, or webhook tools for delivery.
8. If a required capability is unavailable, state the exact missing tool and continue only with the portions that can be executed truthfully. Do not fabricate data.

Read the relevant reference before acting:

- Data fields and persistence: `references/database-schema.md`
- yfinance coverage and caveats: `references/yfinance.md`
- Jin10 MCP news/calendar integration: `references/jin10.md`
- Sentiment and forecasting: `references/modeling.md`
- Deterministic Markdown reporting: `references/reporting.md`
- MCP and messaging: `references/integrations.md`
- Daily orchestration and quality checks: `references/operations.md`
- Local executable workflow: `references/local-runtime.md`

## Local Script Workflow

Use `scripts/run_yfinance_daily.py` when the user wants a direct test, local run, SQLite output, or an MCP-free execution path.

Typical run:

```bash
python scripts/run_yfinance_daily.py --date 20260623 --db work/yfinance-live.db --raw-dir work/yfinance-raw --out outputs/yfinance-brief-20260623.txt --max-futures 100 --cache-dir work/yfinance-cache
```

The script:

- Fetches configured yfinance commodity futures and commodity ETF/proxy symbols.
- Selects up to `--max-futures` liquid futures/proxies by recent data availability, dollar volume proxy, and freshness.
- Fetches option chains where yfinance exposes expirations, primarily ETF/proxy options.
- Fetches yfinance symbol-linked news when exposed.
- Stores normalized tables in SQLite and raw upstream payloads as JSON.
- Produces a deterministic baseline forecast and a daily text brief.

After running the script in `agent` mode, use MCP or SQLite queries to read pending news/context, analyze the news with the host model, submit structured sentiment results, then update or interpret `price_forecast`.

For a full Markdown daily report, render from stored data instead of manually rewriting the report:

```bash
python scripts/render_daily_report.py --date 20260624 --db work/commodity-derivatives-20260624.db --sentiment-json outputs/agent-sentiment-summary-20260624.json --baseline-brief outputs/yfinance-baseline-brief-20260624.txt --out outputs/commodity-derivatives-daily-20260624.md
```

Use the report script after market/news ingestion and sentiment writeback. It front-loads the key views, uses bold concise conclusions, then adds detailed analysis, tables, limitations, and file references.

For a two-phase local automation flow, use `scripts/run_daily_agent_report.ps1`. It runs yfinance ingestion, prepares the pending host-agent sentiment batch, applies filled sentiment results, renders the Markdown report, copies the final SQLite database to `outputs`, adds a data-source annotation section, and verifies report structure. The helper `scripts/agent_sentiment_pipeline.py` provides `pending`, `apply`, `datasource`, and `verify` subcommands and intentionally does not call any external model API.

## Agent-Native Sentiment Loop

When MCP tools are available, use this loop instead of model API calls:

1. Call `get_pending_sentiment_batch` with the trading date, cutoff, max rows, and optional product filters.
2. Analyze every returned news-product-context item with the host model.
3. Return rows in the structured sentiment format below.
4. Call `submit_sentiment_results` to write the results back with model identity, provider `agent`, cutoff, and run metadata.
5. Query forecasts or daily brief data after the write so reports include the newly stored sentiment.

## Automatic News Acquisition

When this skill is triggered for a daily run, fetch news automatically before sentiment analysis. Do not wait for the user to separately ask for news.

Use this priority:

1. Jin10 MCP flash/news/calendar tools when available.
2. yfinance ticker news for selected futures/proxy symbols.
3. Other connected news/search MCP tools if Jin10 and yfinance news are unavailable.

For Jin10, automatically collect:

- `list_flash` pages until the date cutoff, page limit, or item limit is reached.
- `search_flash` for commodity and macro keywords from `references/jin10.md`.
- `list_news` or `search_news` for longer articles.
- `get_news` for selected article details when list items do not include enough text.
- `list_calendar` for scheduled macro events relevant to commodities.

Normalize all fetched rows into `news_raw`, map them into `news_instrument_map`, then prepare or query a pending sentiment batch. If Jin10 MCP is missing, report `missing: Jin10 MCP` and use the best available fallback.

## Run The Analysis

1. Resolve the requested date in `Asia/Shanghai` and record the data cutoff.
2. Fetch yfinance futures bars, configured commodity ETFs, and available option chains through connected tools.
3. Fetch Jin10 flash/news/calendar data when available; otherwise fall back to yfinance ticker news or other connected news tools.
4. Preserve Yahoo symbols, Jin10 IDs, product mapping, market, instrument type, option call/put, strike, expiry, proxy status, source, and retrieval timestamp.
5. Build a target universe of up to 100 liquid yfinance-available commodity futures or configured proxies. Prefer one main continuous future per commodity first, then fill remaining slots with liquid futures, commodity ETFs, and explicitly configured proxies.
6. Select active listed options where yfinance exposes option chains. Commodity futures symbols often lack options; ETF options such as `GLD`, `SLV`, `USO`, `UNG`, and `DBA` are proxies and must be labeled as proxies.
7. Persist raw records and normalized point-in-time tables before model analysis, either through a database MCP or the local SQLite script.
8. Deduplicate news and map each item to every affected commodity, futures product, and option underlying; keep many-to-many mappings.
9. Analyze each news-product pair directly with the host model using only information available before the cutoff. In agent mode, never call an external model service.
10. Submit structured sentiment through MCP or an authorized database write path before forecast aggregation.
11. Combine sentiment with recent returns, high-low range, volume, open interest, main/secondary contract behavior, option volume/open interest, implied volatility, skew, and put/call activity when available.
12. Produce research forecasts with direction probability, expected return range, volatility regime, confidence, explanation, model identity, and cutoff. Never present forecasts as trading instructions.
13. Render the daily Markdown report with `scripts/render_daily_report.py` from stored SQLite/JSON results so layout, ranking, and tables are deterministic and fast. Put the views section before coverage details.
14. Persist or send results only through tools already authorized in the session.

## Return Structured Sentiment

For every news-product pair return:

```json
{
  "news_id": "source-stable identifier",
  "product_code": "GC=F",
  "sentiment": 0.35,
  "relevance": 0.9,
  "confidence": 0.75,
  "event_type": "supply_disruption",
  "impact_horizon": "days",
  "novelty": 0.7,
  "source_reliability": 0.8,
  "rationale": "Concise evidence-based explanation",
  "data_cutoff": "timezone-aware timestamp"
}
```

Keep `sentiment` in `[-1, 1]` and all quality scores in `[0, 1]`. Evaluate price impact for the specified product rather than generic positive or negative language.

## Enforce Research Quality

- Exclude news published after the cutoff.
- Weight aggregation by relevance, confidence, novelty, source reliability, and exponential time decay.
- Never relabel global Yahoo futures, ETF options, or OTC instruments as Chinese domestic exchange contracts.
- When the user asks for domestic Chinese derivatives using yfinance, report the yfinance coverage gap explicitly and proceed with available yfinance symbols or user-configured proxies.
- Report missing fields, stale data, and universe shortfalls explicitly.
- Return `insufficient_data` instead of inventing a forecast.
- Record source, cutoff, assumptions, and host model identity when exposed by the agent environment.
