# Sentiment And Forecasting

## Agent-native sentiment

Use the host agent's current model when `AI_SENTIMENT_PROVIDER=agent`, which is the default. Do not call a second model API in Codex, Claude Code, or any host agent with native model capability. Analyze every news-product pair separately because one event can support one commodity and hurt another.

Provider modes:

- `agent`: host agent reads pending batches through MCP/database tools and writes results back. No model API key is required.
- `api`: unattended Python scheduler calls an external model API only when no host agent is present.
- `local`: unattended Python scheduler calls a local model service only when no host agent is present.

Judge expected price direction, not the article's writing tone. Return sentiment, relevance, confidence, event type, impact horizon, novelty, source reliability, rationale, and cutoff. Use only news and market observations available before the cutoff.

Aggregate sentiment with:

`sentiment * relevance * confidence * novelty * source_reliability * time_decay`

Use a configurable exponential half-life and disclose it in the result.

## Market context

Use available recent returns, high-low range, volume, futures volume, ETF volume, option open interest, implied volatility, skew, and put/call activity. Treat missing features as missing; never substitute invented values.

## Forecast output

For futures, return next-session direction probability, expected return or range, volatility regime, confidence, and explanation. For options, account for underlying direction, implied-volatility behavior, time to expiry, moneyness, and liquidity.

Use this decision stack:

1. Historical base rate from the database for similar return/volume/open-interest/sentiment regimes when enough history is available.
2. Recent market features from yfinance futures, ETF, and option-chain data.
3. Aggregated point-in-time news sentiment and event-type reasoning.
4. Cross-commodity macro and supply-chain consistency checks.

Prefer calibrated cross-product reasoning over unsupported precision. Return `insufficient_data` when history, liquidity, mapping, or cutoff integrity is inadequate. Label every result as research rather than execution advice.
