# Daily Commodity Derivatives Automation

This workspace now has a reusable two-phase workflow.

## Phase 1: Ingest And Prepare Sentiment

```powershell
.\scripts\run_daily_agent_report.ps1 -Date 20260625 -Cutoff '2026-06-25T15:30:00+08:00'
```

This runs yfinance ingestion, writes SQLite/raw data, and creates:

- `outputs/pending-sentiment-batch-YYYYMMDD.json`
- `outputs/agent-sentiment-results-template-YYYYMMDD.json`

No external model API is called.

## Phase 2: Host Agent Applies Sentiment

Ask Codex/host agent to fill the template with structured sentiment results.
Then rerun:

```powershell
.\scripts\run_daily_agent_report.ps1 -Date 20260625 -Cutoff '2026-06-25T15:30:00+08:00' -SkipYfinance -SentimentResults .\outputs\agent-sentiment-results-filled-20260625.json
```

This writes `sentiment_result`, updates agent-adjusted forecasts, renders the Markdown report, copies the final database to `outputs`, adds a `数据来源标注` section, and verifies report structure.

## Refresh Data Source Labels Only

After a report already exists, refresh the data-source annotation without rerunning market data:

```powershell
& 'C:\Users\rrzu\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' .\scripts\agent_sentiment_pipeline.py datasource `
  --date 20260625 `
  --db .\outputs\commodity-derivatives-rerun-20260625.db `
  --report .\outputs\commodity-derivatives-daily-rerun-20260625.md `
  --summary-json .\outputs\agent-sentiment-summary-rerun-20260625.json `
  --baseline-brief .\outputs\yfinance-baseline-brief-rerun-20260625.txt `
  --cutoff '2026-06-25T12:51:13+08:00'
```

## Notes

- yfinance symbols are global futures or ETF/ETN proxies, not Chinese exchange-native contracts.
- ETF option chains such as `GLD`, `SLV`, `USO`, `UNG`, and `DBA` are proxy option chains.
- Jin10 MCP acquisition still lives at the host-agent/tool layer unless a script-accessible MCP client is added.
- The report renderer remains `render_daily_report.py` from the installed `analyze-cn-derivatives` skill.
