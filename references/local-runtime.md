# Local Runtime Workflow

Use this reference when the user asks to test ingestion, run without MCP tools, generate a local brief, or restore the earlier executable behavior.

The local script is primarily an ingestion and baseline-forecast path. It does not replace agent-native sentiment analysis.

## Command

Run from the workspace root:

```bash
python outputs/analyze-cn-derivatives/scripts/run_yfinance_daily.py --date YYYYMMDD --db work/yfinance-live.db --raw-dir work/yfinance-raw --out outputs/yfinance-brief-YYYYMMDD.txt --max-futures 100 --cache-dir work/yfinance-cache
```

If `python` is unavailable, try the bundled Codex Python, the workspace venv, or a user-provided Python. If `yfinance` is missing, report the dependency clearly instead of silently changing data sources. Prefer the tested `yfinance==0.2.66` series for the local script path.

## Outputs

- SQLite database at `--db`.
- Raw yfinance JSON under `--raw-dir`.
- Text daily brief at `--out`.

Primary SQLite tables:

- `instrument_master`
- `futures_daily`
- `options_daily`
- `news_raw`
- `universe_snapshot`
- `active_option_snapshot`
- `price_forecast`
- `run_log`

## AI Sentiment Step

Default mode is `AI_SENTIMENT_PROVIDER=agent`. The script does not call an external LLM in this mode. After data ingestion:

1. Query `news_raw` for the requested date and cutoff.
2. Map each news row to affected instruments using title/summary and product metadata.
3. Use the host model to produce structured sentiment rows following `references/modeling.md`.
4. Store rows in `sentiment_result` if a database write path is available.
5. Reinterpret `price_forecast` by combining baseline market features with the sentiment aggregate.

Unattended Python mode may later support:

- `AI_SENTIMENT_PROVIDER=api`: call a configured external model API from Python.
- `AI_SENTIMENT_PROVIDER=local`: call a configured local model service from Python.

Keep these as optional fallbacks. Do not require them for Codex or Claude Code use.

## Scope Notes

- Data source remains yfinance.
- Yahoo symbols are global futures/proxy symbols. Do not label them as Chinese exchange contracts.
- yfinance option coverage is mostly equity/ETF option chains; futures option chains are often absent.
- The script supports "up to 100" symbols but the actual count depends on yfinance availability and recent data freshness.
