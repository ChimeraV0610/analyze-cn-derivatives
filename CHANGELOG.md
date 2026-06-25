# Changelog

All notable changes to this project will be documented in this file.

The format follows the spirit of [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project uses semantic versioning where practical.

## [0.1.0] - 2026-06-25

### Added

- Initial `analyze-cn-derivatives` Codex skill package.
- `SKILL.md` with trigger description, operating rules, data-source priority, and agent-native sentiment workflow.
- yfinance local ingestion script: `scripts/run_yfinance_daily.py`.
- Deterministic Markdown report renderer: `scripts/render_daily_report.py`.
- Agent-native sentiment helper: `scripts/agent_sentiment_pipeline.py`.
  - `pending` subcommand to build host-agent sentiment batches from SQLite.
  - `apply` subcommand to write structured sentiment results and update forecasts.
  - `datasource` subcommand to add or refresh report data-source labels.
  - `verify` subcommand to validate report structure and core database counts.
- PowerShell orchestration script: `scripts/run_daily_agent_report.ps1`.
  - Supports yfinance ingestion.
  - Supports local dependency installation for `yfinance==0.2.66`.
  - Supports two-phase host-agent sentiment application.
  - Copies final SQLite output to `outputs`.
  - Adds report data-source annotations.
  - Runs report verification.
- Reference documentation:
  - `references/database-schema.md`
  - `references/yfinance.md`
  - `references/jin10.md`
  - `references/modeling.md`
  - `references/reporting.md`
  - `references/integrations.md`
  - `references/operations.md`
  - `references/local-runtime.md`
  - `references/daily-automation.md`
- GitHub-ready `README.md` with download, install, configuration, and run instructions.
- MIT `LICENSE`.
- `.gitignore` for runtime databases, reports, raw payloads, cache directories, local dependency folders, and secrets.

### Notes

- Default sentiment mode is `AI_SENTIMENT_PROVIDER=agent`.
- The skill does not call OpenAI API, Claude API, or other external model APIs in agent mode.
- yfinance global futures and ETF/ETN proxies are explicitly documented as non-Chinese-exchange-native instruments.
- Jin10 MCP is preferred for news and calendar data; yfinance ticker news can be used as a fallback or supplement.
