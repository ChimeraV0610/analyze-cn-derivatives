# MCP And Messaging

Use MCP as the boundary for live data and actions. Discover callable tools in the current session rather than assuming a specific server implementation.

Useful finance tool capabilities include yfinance ticker history, market snapshots, futures history for Yahoo futures symbols, option-chain retrieval, Jin10 flash/news/calendar retrieval, symbol-linked news, pending news-product batches, sentiment submission, forecasts, daily briefs, and pipeline status. Keep mutation tools authenticated and require explicit user intent for writes.

## Agent-Native MCP Contract

Prefer an MCP server that exposes model-neutral data tools. The MCP should not bind sentiment analysis to one model vendor; Codex, Claude Code, or another host agent performs the reasoning.

Core tools:

- `get_pending_sentiment_batch(request)`: read news rows that need analysis plus point-in-time market and option context.
- `submit_sentiment_results(request)`: write host-agent sentiment rows and update status/audit metadata.

`get_pending_sentiment_batch` request shape:

```json
{
  "trade_date": "20260623",
  "cutoff": "2026-06-23T15:30:00+08:00",
  "max_items": 50,
  "products": ["GC=F", "GLD"],
  "include_market_context": true,
  "include_option_context": true
}
```

`get_pending_sentiment_batch` response shape:

```json
{
  "batch_id": "20260623-001",
  "data_cutoff": "2026-06-23T15:30:00+08:00",
  "items": [
    {
      "news_id": "stable-news-id",
      "product_code": "GC=F",
      "product_name": "GOLD",
      "title": "news title",
      "summary": "news summary or body excerpt",
      "published_at": "2026-06-23T10:00:00+08:00",
      "source": "Yahoo Finance",
      "market_context": {
        "recent_returns": [],
        "volume": null,
        "volatility": null
      },
      "option_context": {
        "put_call_activity": null,
        "iv_level": null,
        "skew": null
      }
    }
  ]
}
```

`submit_sentiment_results` request shape:

```json
{
  "batch_id": "20260623-001",
  "provider": "agent",
  "model_identity": "codex-or-claude-host-model",
  "data_cutoff": "2026-06-23T15:30:00+08:00",
  "results": [
    {
      "news_id": "stable-news-id",
      "product_code": "GC=F",
      "sentiment": 0.35,
      "relevance": 0.9,
      "confidence": 0.75,
      "event_type": "supply_disruption",
      "impact_horizon": "days",
      "novelty": 0.7,
      "source_reliability": 0.8,
      "rationale": "Concise evidence-based explanation"
    }
  ]
}
```

For Feishu, DingTalk, and WeCom, prefer an installed connector or official bot/application MCP. Use short chat summaries and attach or link detailed tables when the connector supports files. For personal WeChat, avoid unofficial production automation; prefer Enterprise WeChat/WeCom, bot webhooks, or an approved bridge.

Minimum MCP contract for a complete run:

- `yfinance.history(symbols, start, end, interval)` or equivalent read tool.
- `yfinance.options(symbol)` and `yfinance.option_chain(symbol, expiry)` or equivalent option-chain tools.
- Jin10 MCP tools such as `list_flash`, `search_flash`, `list_news`, `search_news`, `get_news`, and `list_calendar` for preferred news/calendar coverage.
- `yfinance.news(symbol)` or an equivalent market-news search tool as fallback or supplement.
- `get_pending_sentiment_batch(request)` for model-neutral context retrieval.
- `submit_sentiment_results(request)` for model-neutral sentiment persistence.
- `db.upsert(table, rows)` and `db.query(sql_or_structured_query)` or equivalent persistence tools.
- `messages.send(channel, recipient, text, attachments)` or equivalent delivery tool.
- Optional `automation.schedule` or the host's native recurring automation surface for daily execution.

Never reveal connector credentials, database secrets, or private message contents. Respect workspace authorization, recipient scope, rate limits, and audit requirements.

When a connector is missing, report the missing capability precisely, for example: `missing: Jin10 MCP`, `missing: get_pending_sentiment_batch MCP`, `missing: submit_sentiment_results MCP`, `missing: yfinance MCP`, `missing: database write MCP`, or `missing: Feishu send MCP`.
