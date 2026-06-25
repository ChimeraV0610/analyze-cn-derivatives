# analyze-cn-derivatives

`analyze-cn-derivatives` 是一个 Codex skill，用于生成商品衍生品日报。它使用 yfinance 拉取全球商品期货和 ETF/ETN 代理行情、可用期权链，优先使用 Jin10 MCP 获取快讯/新闻/财经日历，并让 Codex host agent 自己完成情绪判断和方向预测。

默认模式是：

```text
AI_SENTIMENT_PROVIDER=agent
```

这表示情绪分析由 Codex/host agent 完成，不调用 OpenAI API、Claude API 或其他外部模型 API。

## 功能

- 拉取 yfinance 商品期货和 ETF/ETN 代理行情。
- 拉取 yfinance 可用期权链，主要是 `GLD`、`SLV`、`USO`、`UNG`、`DBA` 等 ETF/ETN 代理期权。
- 优先使用 Jin10 MCP 获取 `list_flash`、`search_flash`、`list_news`、`search_news`、`get_news`、`list_calendar`。
- Jin10 MCP 不可用时，可降级使用 yfinance ticker news。
- 将行情、期权、新闻、映射、情绪、预测写入 SQLite。
- 渲染 Markdown 日报，结构包含观点速览、覆盖摘要、情绪聚合、方向预测、期权观察、数据来源标注、数据质量限制。
- 明确标注 yfinance 全球期货/ETF 代理，不把它们写成中国交易所原生合约。

## 下载到哪里

Codex 会从本机 skills 目录加载 skill。推荐把仓库 clone 到以下位置。

Windows:

```powershell
git clone https://github.com/ChimeraV0610/analyze-cn-derivatives.git `
  "$env:USERPROFILE\.codex\skills\analyze-cn-derivatives"
```

macOS/Linux:

```bash
git clone https://github.com/ChimeraV0610/analyze-cn-derivatives.git \
  ~/.codex/skills/analyze-cn-derivatives
```

如果目录已经存在，先更新：

```powershell
cd "$env:USERPROFILE\.codex\skills\analyze-cn-derivatives"
git pull
```

## 目录结构

```text
SKILL.md
README.md
CHANGELOG.md
LICENSE
agents/
references/
scripts/
  run_yfinance_daily.py
  render_daily_report.py
  agent_sentiment_pipeline.py
  run_daily_agent_report.ps1
```

## 需要准备什么

### 1. Codex

安装后把仓库放到 `.codex/skills/analyze-cn-derivatives`。重新打开 Codex 或开启新线程后，即可用：

```text
请使用 $analyze-cn-derivatives 运行今日商品衍生品日报
```

### 2. Python

需要 Python 3.10+。Codex 桌面版通常自带 Python runtime；普通终端用户可使用系统 Python。

### 3. yfinance

脚本支持自动把 `yfinance==0.2.66` 安装到本地 `work` 目录：

```powershell
.\scripts\run_daily_agent_report.ps1 -Date 20260625 -InstallYfinance
```

也可以手动安装：

```powershell
python -m pip install yfinance pandas numpy
```

### 4. Jin10 MCP，可选但推荐

有 Jin10 MCP 时，日报会优先使用 Jin10 快讯、新闻、文章详情和财经日历。没有 Jin10 MCP 时，流程仍可运行，但新闻和日历能力会降级。

Jin10 凭据不要写进仓库。应配置在本机 MCP client 或 Codex MCP 配置里，例如通过环境变量：

```powershell
$env:JIN10_MCP_TOKEN = "<your-token>"
```

然后在 Codex MCP 中配置 Jin10 server。具体 MCP 配置方式以你当前 Codex 版本为准。

## 在 Codex 里使用

最推荐的方式是直接让 Codex 触发 skill：

```text
请使用 $analyze-cn-derivatives 运行今日商品衍生品日报。
要求 AI_SENTIMENT_PROVIDER=agent，行情和期权使用 yfinance，新闻优先使用 Jin10 MCP。
```

Codex 会读取 `SKILL.md` 和 `references/`，按可用工具执行：

1. 拉取 yfinance 行情和期权链。
2. 优先拉取 Jin10 快讯、新闻、文章详情和财经日历。
3. 归一化新闻和品种映射。
4. 使用 host agent 做情绪判断。
5. 写入 SQLite。
6. 生成方向预测。
7. 使用 `render_daily_report.py` 渲染 Markdown 日报。

## 在终端里使用

如果只在终端里跑，推荐两阶段流程。

### 阶段 1：抓行情并生成待判断情绪批次

在一个工作目录中运行，不建议直接在 skill 目录里生成产物：

```powershell
mkdir commodity-report-run
cd commodity-report-run

& "$env:USERPROFILE\.codex\skills\analyze-cn-derivatives\scripts\run_daily_agent_report.ps1" `
  -Date 20260625 `
  -Cutoff "2026-06-25T15:30:00+08:00" `
  -InstallYfinance
```

这会生成：

```text
work/
outputs/
  pending-sentiment-batch-YYYYMMDD.json
  agent-sentiment-results-template-YYYYMMDD.json
  yfinance-baseline-brief-YYYYMMDD.txt
```

### 阶段 2：由 Codex/host agent 填写情绪结果

让 Codex 根据 `pending-sentiment-batch-YYYYMMDD.json` 填写结构化情绪结果，保存成：

```text
outputs/agent-sentiment-results-filled-YYYYMMDD.json
```

然后运行：

```powershell
& "$env:USERPROFILE\.codex\skills\analyze-cn-derivatives\scripts\run_daily_agent_report.ps1" `
  -Date 20260625 `
  -Cutoff "2026-06-25T15:30:00+08:00" `
  -SkipYfinance `
  -SentimentResults ".\outputs\agent-sentiment-results-filled-20260625.json"
```

输出包括：

```text
outputs/
  commodity-derivatives-YYYYMMDD.db
  commodity-derivatives-daily-YYYYMMDD.md
  agent-sentiment-summary-YYYYMMDD.json
```

## 单独刷新数据来源标注

如果日报已经生成，只想刷新 `## 数据来源标注` 章节：

```powershell
python "$env:USERPROFILE\.codex\skills\analyze-cn-derivatives\scripts\agent_sentiment_pipeline.py" datasource `
  --date 20260625 `
  --db ".\outputs\commodity-derivatives-20260625.db" `
  --report ".\outputs\commodity-derivatives-daily-20260625.md" `
  --summary-json ".\outputs\agent-sentiment-summary-20260625.json" `
  --baseline-brief ".\outputs\yfinance-baseline-brief-20260625.txt" `
  --cutoff "2026-06-25T15:30:00+08:00"
```

## 常见问题

### yfinance 日线为什么有时是昨天？

yfinance 的日线通常代表交易所已完成的最新交易日。比如北京时间白天运行时，美国市场当日交易尚未收盘，最新完整日线可能仍是前一交易日。

### 这是中国期货交易所数据吗？

不是。yfinance 中的 `CL=F`、`GC=F`、`SI=F` 等是 Yahoo 全球期货符号，`GLD`、`SLV`、`USO` 等是 ETF/ETN 代理。报告会明确标注它们不是中国交易所原生主力合约。

### 没有 Jin10 MCP 能用吗？

能。行情、期权、SQLite 和基础报告仍可运行，但新闻和财经日历覆盖会降级，日报应明确报告 `missing: Jin10 MCP` 或相应降级说明。

### 会调用外部模型 API 吗？

默认不会。`AI_SENTIMENT_PROVIDER=agent` 表示 Codex/host agent 自己完成情绪判断。脚本只准备批次、写回结果、聚合和渲染。

## 安全边界

不要提交或公开：

- API key
- MCP token
- `.env`
- SQLite 数据库
- raw market/news payload
- 生成的日报
- 用户私有配置

仓库的 `.gitignore` 已默认排除这些运行产物。

## 许可

MIT License，见 [LICENSE](LICENSE)。
