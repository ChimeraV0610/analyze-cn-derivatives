# yfinance Data Rules

Use yfinance only through a yfinance-capable tool, MCP server, connector, or existing project capability already available to the host agent. If none is connected, report that live retrieval is unavailable; do not install a local runtime automatically.

Core capability expected from the connector:

- Ticker history for futures symbols, commodity ETFs, and configured proxies.
- Option expiration discovery and option-chain retrieval where Yahoo exposes chains.
- Symbol-linked news where Yahoo exposes news.
- Basic ticker metadata such as exchange, currency, quote type, and retrieval timestamp when available.

Coverage is symbol-dependent. yfinance is not an exchange-grade source for Chinese domestic futures contract masters, settlement, open interest, or listed commodity option masters. Never claim full domestic Chinese coverage from yfinance alone.

Universe construction:

1. Start with configured commodity futures symbols exposed by Yahoo, such as continuous futures where available.
2. Add liquid commodity ETFs or other explicitly configured proxies when futures or option-chain coverage is missing.
3. Score liquidity using available volume, recent bar completeness, option-chain availability, and configured priority.
4. Select one main symbol per commodity first, then add liquid secondary symbols until 100 symbols or until the eligible yfinance universe is exhausted.
5. Keep all original Yahoo symbols exactly as retrieved.

Option selection:

1. Select only option chains that yfinance actually exposes for the symbol.
2. Commodity futures symbols may not expose options. In that case use configured ETF option proxies only if the user accepts proxy analysis.
3. Rank option contracts by volume, open interest, moneyness, bid/ask availability, implied volatility, and time to expiry.
4. Prefer near-month and next-month active calls and puts around at-the-money strikes, plus high-liquidity wings.
5. Record whether each option is a direct listed option on the queried symbol or a proxy option.

News:

Use yfinance symbol-linked news as the first source. Deduplicate repeated stories, preserve source and publication time, and map shared stories to every affected commodity. Do not use current news for historical backfills.

Confirm Yahoo/yfinance licensing before commercial redistribution or production trading use.
