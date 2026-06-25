# Jin10 MCP Integration

Use this reference when a Jin10 MCP server is available. Treat Jin10 as the preferred source for Chinese financial flash news, market news, and economic-calendar events. Treat yfinance ticker news as a fallback or supplement.

Never store Bearer tokens in this skill package, scripts, reports, SQLite tables, or versioned files. Configure credentials only in the host MCP client.

## Connection

Expected remote MCP server:

```json
{
  "mcpServers": {
    "jin10": {
      "serverUrl": "https://mcp.jin10.com/mcp",
      "headers": {
        "Content-Type": "application/json",
        "Authorization": "Bearer <JIN10_BEARER_TOKEN>"
      }
    }
  }
}
```

Use standard MCP flow:

1. `initialize`
2. `notifications/initialized`
3. `tools/list` and optionally `resources/list`
4. `tools/call`

Prefer protocol version `2025-11-25` when the client allows explicit version selection.

Read machine data from `result.structuredContent`. Use `result.content` only as human-readable fallback text.

Pagination:

- Request parameter: `cursor`
- Response next cursor: `data.next_cursor`
- Response has more: `data.has_more`

## Tools

Known Jin10 tools:

- `get_quote({ code })`: real-time quote.
- `get_kline({ code, time?, count? })`: k-line bars.
- `list_flash({ cursor? })`: latest flash list.
- `search_flash({ keyword })`: flash search by keyword.
- `list_news({ cursor? })`: latest news/article list.
- `search_news({ keyword, cursor? })`: news/article search by keyword.
- `get_news({ id })`: article detail.
- `list_calendar({})`: economic calendar.

Known resource:

- `quote://codes`: supported quote code list.

Do not pass undeclared parameters. Use `cursor` for pagination; do not use `offset`.

## Field Mapping

Quote response fields:

- `data.code`
- `data.name`
- `data.time`
- `data.open`
- `data.close`
- `data.high`
- `data.low`
- `data.volume`
- `data.ups_price`
- `data.ups_percent`

K-line response:

- `data.code`
- `data.name`
- `data.klines[]`
- Each k-line includes `open`, `high`, `low`, `close`, `time`, `volume`.

Flash/news list response:

- `data.items`
- `data.next_cursor`
- `data.has_more`

Article detail response:

- `data.id`
- `data.title`
- `data.introduction`
- `data.time`
- `data.url`
- `data.content`

Calendar response:

- `data[]`
- Each item includes `pub_time`, `star`, `title`, `previous`, `consensus`, `actual`, `revised`, `affect_txt`.

## Commodity Keyword Mapping

Map Jin10 flash/news/calendar items to yfinance symbols before sentiment analysis:

- Gold: `黄金`, `金价`, `现货黄金`, `XAU`, `美联储`, `美元`, `CPI`, `非农`, `通胀`, `避险` -> `GC=F`, `GLD`
- Silver: `白银`, `银价`, `XAG` -> `SI=F`, `SLV`
- WTI/Brent oil: `原油`, `WTI`, `布伦特`, `OPEC`, `欧佩克`, `EIA`, `API库存`, `地缘`, `中东` -> `CL=F`, `BZ=F`, `USO`, `BNO`
- Copper: `铜`, `现货铜`, `LME`, `中国需求`, `制造业`, `PMI` -> `HG=F`, `CPER`
- Natural gas: `天然气`, `EIA天然气库存`, `LNG`, `欧洲气价` -> `NG=F`, `UNG`
- Agriculture: `玉米`, `大豆`, `豆粕`, `豆油`, `小麦`, `USDA`, `天气` -> `ZC=F`, `ZS=F`, `ZM=F`, `ZL=F`, `ZW=F`
- FX/macroeconomic drivers: `美元`, `美债收益率`, `日元`, `人民币`, `欧洲央行`, `日本央行` -> map to affected metals, oil, and CNH-sensitive proxies when relevant.

Use `news_instrument_map.source_rule` values such as `jin10_keyword_gold`, `jin10_keyword_oil`, or `jin10_calendar_macro`.

## Ingestion Workflow

When the daily derivatives skill runs and Jin10 MCP is available, fetch news automatically before sentiment analysis:

1. Call `list_flash` for the latest event stream. Page with `cursor` until the desired cutoff, page limit, or item limit.
2. Call `search_flash` for commodity and macro keywords when building a targeted daily batch.
3. Call `list_news` or `search_news` for longer-form articles. Use `get_news` for detail when an article is selected for analysis.
4. Call `list_calendar` for scheduled macro events.
5. Normalize all rows into `news_raw` with `source='jin10'`.
6. Map rows to instruments in `news_instrument_map`.
7. Use `get_pending_sentiment_batch` or database queries to prepare agent-native sentiment analysis.

Suggested daily keyword set:

`黄金`, `白银`, `原油`, `WTI`, `布伦特`, `欧佩克`, `EIA`, `铜`, `天然气`, `玉米`, `大豆`, `小麦`, `美联储`, `美元`, `CPI`, `非农`, `通胀`, `美债收益率`, `地缘`, `中东`

## Error Handling

- If a tool returns `isError=true`, treat it as a tool/business error.
- If JSON-RPC returns `error`, treat it as a protocol error.
- If Jin10 MCP is unavailable, report `missing: Jin10 MCP` and fall back to yfinance ticker news only when the user accepts reduced news coverage.
