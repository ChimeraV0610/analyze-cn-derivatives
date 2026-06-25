# Data Contract And Storage

Use an already connected database, warehouse, spreadsheet, or document store. Do not create a local database merely to satisfy this skill.

Recommended production shape:

- Use PostgreSQL or another relational database as the system of record for normalized daily data, news mappings, model output, and audit metadata.
- Use object storage or document storage for raw yfinance payloads and full news text when available.
- Use a warehouse or analytical database for heavier history scans if the database MCP exposes one.
- Use spreadsheets only for lightweight review exports, not as the primary store.

## Logical datasets

- `instrument_master`: Yahoo symbol, product, market, instrument type, underlying, call/put, strike, expiry, currency, exchange when exposed, proxy status, and active status.
- `futures_daily`: Yahoo symbol, trade date, open, high, low, close, adjusted close when exposed, volume, and retrieval metadata.
- `futures_mapping`: trade date, product, selected symbol, rank, liquidity score, source rule, and proxy status.
- `options_daily`: option contract symbol, trade date, last price, bid, ask, volume, open interest, implied volatility, underlying, call/put, strike, expiry, in-the-money flag, and proxy status.
- `news_raw`: stable source ID, timestamp, source such as `jin10` or `yfinance`, title, body, URL, content hash, and raw-source metadata when available.
- `news_instrument_map`: many-to-many news/product mapping, relevance, and source rule such as `jin10_keyword_gold` or `yfinance_symbol_news`.
- `sentiment_result`: batch ID, provider (`agent`, `api`, or `local`), structured model analysis, cutoff, and model identity.
- `universe_snapshot`: dated futures ranking, liquidity score, and selection reason.
- `active_option_snapshot`: dated active option selection and proxy status.
- `price_forecast`: probability, return range, volatility, confidence, explanation, and cutoff.

## Rules

- Key daily market rows by Yahoo symbol and trade date.
- Deduplicate news by stable provider ID or normalized content hash.
- Keep timestamps timezone-aware and trading dates explicit.
- Preserve source attribution and retrieval time.
- Never overwrite historical model output without retaining model identity and cutoff.
- Preserve sentiment provider and batch ID so Codex, Claude Code, Python API mode, and local model mode can coexist in the same store.
- Query only records available at the requested point in time.
- Store nullable fields as null, not zero, when the upstream field is missing.
- Partition or index daily market tables by trade date and Yahoo symbol; index news by published time and content hash.
- Keep raw ingestion status separately from model status so partial market-data success does not masquerade as a completed analysis.
