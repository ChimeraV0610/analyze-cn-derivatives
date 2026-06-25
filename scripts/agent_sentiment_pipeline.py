#!/usr/bin/env python3
"""Local helper for the agent-native commodity derivatives workflow.

This script intentionally does not call any model API. It prepares sentiment
work for the host agent, writes host-agent results back to SQLite, updates
agent-adjusted forecasts, and verifies the rendered Markdown report.
"""

from __future__ import annotations

import argparse
import json
import math
import sqlite3
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any


def now_iso() -> str:
    return datetime.now().astimezone().isoformat()


def clean_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except Exception:
        return None
    if math.isnan(number) or math.isinf(number):
        return None
    return number


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "select 1 from sqlite_master where type='table' and name=?",
        (name,),
    ).fetchone()
    return row is not None


def rows(conn: sqlite3.Connection, sql: str, params: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
    try:
        return list(conn.execute(sql, params))
    except sqlite3.Error:
        return []


def scalar(conn: sqlite3.Connection, sql: str, params: tuple[Any, ...] = ()) -> Any:
    try:
        row = conn.execute(sql, params).fetchone()
    except sqlite3.Error:
        return None
    return row[0] if row else None


def load_products(conn: sqlite3.Connection, trade_date: str) -> dict[str, str]:
    products: dict[str, str] = {}
    if table_exists(conn, "instrument_master"):
        for row in rows(conn, "select symbol, product from instrument_master"):
            products[row["symbol"]] = row["product"]
    if table_exists(conn, "universe_snapshot"):
        for row in rows(conn, "select symbol, product from universe_snapshot where trade_date=?", (trade_date,)):
            products[row["symbol"]] = row["product"]
    return products


def market_context(conn: sqlite3.Connection, symbol: str) -> dict[str, Any]:
    bars = rows(
        conn,
        """
        select trade_date, open, high, low, close, volume
        from futures_daily
        where symbol=?
        order by trade_date desc
        limit 6
        """,
        (symbol,),
    )
    returns: list[float] = []
    closes = [clean_float(row["close"]) for row in bars]
    for newer, older in zip(closes, closes[1:]):
        if newer is not None and older not in (None, 0):
            returns.append((newer / older) - 1.0)
    latest = dict(bars[0]) if bars else {}
    return {
        "latest_bar": latest,
        "recent_returns": returns,
        "latest_market_date": latest.get("trade_date") if latest else None,
    }


def option_context(conn: sqlite3.Connection, symbol: str) -> dict[str, Any]:
    row = conn.execute(
        """
        select count(*) as contracts,
          sum(coalesce(volume, 0)) as volume,
          sum(coalesce(open_interest, 0)) as open_interest,
          avg(implied_volatility) as avg_iv
        from options_daily
        where underlying=?
        """,
        (symbol,),
    ).fetchone()
    return dict(row) if row else {"contracts": 0, "volume": None, "open_interest": None, "avg_iv": None}


def make_pending(args: argparse.Namespace) -> None:
    db_path = Path(args.db)
    out_path = Path(args.out)
    template_path = Path(args.template_out) if args.template_out else None
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if template_path:
        template_path.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        products = load_products(conn, args.date)
        mapped = rows(
            conn,
            """
            select n.news_id, n.published_at, n.source, n.title, n.summary, n.url,
              m.symbol, m.product, m.relevance, m.source_rule
            from news_raw n
            join news_instrument_map m on m.news_id=n.news_id
            order by coalesce(n.published_at, '') desc, n.news_id, m.symbol
            limit ?
            """,
            (args.max_items,),
        )
        items = []
        for row in mapped:
            symbol = row["symbol"]
            items.append(
                {
                    "news_id": row["news_id"],
                    "product_code": symbol,
                    "product_name": row["product"] or products.get(symbol),
                    "title": row["title"],
                    "summary": row["summary"],
                    "published_at": row["published_at"],
                    "source": row["source"],
                    "url": row["url"],
                    "mapping": {
                        "relevance": row["relevance"],
                        "source_rule": row["source_rule"],
                    },
                    "market_context": market_context(conn, symbol),
                    "option_context": option_context(conn, symbol),
                }
            )

    batch = {
        "batch_id": f"{args.date}-agent-pending-001",
        "trade_date": args.date,
        "data_cutoff": args.cutoff,
        "provider": "agent",
        "instructions": [
            "Analyze expected price impact for each news/product pair.",
            "Do not call an external model API.",
            "Keep sentiment in [-1, 1] and quality scores in [0, 1].",
            "Global Yahoo futures and ETF options are not Chinese exchange-native contracts.",
        ],
        "items": items,
    }
    out_path.write_text(json.dumps(batch, ensure_ascii=False, indent=2), encoding="utf-8")

    if template_path:
        template = {
            "batch_id": batch["batch_id"],
            "provider": "agent",
            "model_identity": args.model_identity,
            "data_cutoff": args.cutoff,
            "results": [
                {
                    "news_id": item["news_id"],
                    "product_code": item["product_code"],
                    "sentiment": 0.0,
                    "relevance": item["mapping"]["relevance"] if item["mapping"]["relevance"] is not None else 0.5,
                    "confidence": 0.5,
                    "event_type": "needs_agent_judgment",
                    "impact_horizon": "days",
                    "novelty": 0.5,
                    "source_reliability": 0.7,
                    "rationale": "Fill this with host-agent reasoning before applying.",
                }
                for item in items
            ],
        }
        template_path.write_text(json.dumps(template, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps({"pending": str(out_path), "items": len(items), "template": str(template_path) if template_path else None}, ensure_ascii=False))


def load_results(path: Path) -> tuple[str | None, str | None, str | None, list[dict[str, Any]]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, list):
        return None, None, None, payload
    if not isinstance(payload, dict):
        raise SystemExit("Sentiment results must be a JSON object or array.")
    results = payload.get("results")
    if not isinstance(results, list):
        raise SystemExit("Sentiment results object must contain a results array.")
    return (
        payload.get("batch_id"),
        payload.get("model_identity"),
        payload.get("data_cutoff"),
        results,
    )


def validate_result(row: dict[str, Any]) -> dict[str, Any]:
    required = ["news_id", "product_code", "sentiment", "relevance", "confidence", "event_type", "impact_horizon", "novelty", "source_reliability", "rationale"]
    missing = [key for key in required if key not in row]
    if missing:
        raise SystemExit(f"Sentiment row missing fields: {missing}")
    output = dict(row)
    output["sentiment"] = clamp(float(output["sentiment"]), -1.0, 1.0)
    for key in ("relevance", "confidence", "novelty", "source_reliability"):
        output[key] = clamp(float(output[key]), 0.0, 1.0)
    output["news_id"] = str(output["news_id"])
    output["product_code"] = str(output["product_code"])
    output["event_type"] = str(output["event_type"])
    output["impact_horizon"] = str(output["impact_horizon"])
    output["rationale"] = str(output["rationale"])
    return output


def aggregate_sentiment(conn: sqlite3.Connection, provider: str, model_identity: str, cutoff: str) -> tuple[dict[str, float], dict[str, list[str]]]:
    raw = rows(
        conn,
        """
        select product_code, sentiment, relevance, confidence, novelty, source_reliability, event_type
        from sentiment_result
        where provider=? and model_identity=? and data_cutoff=?
        """,
        (provider, model_identity, cutoff),
    )
    numer: dict[str, float] = defaultdict(float)
    denom: dict[str, float] = defaultdict(float)
    events: dict[str, list[str]] = defaultdict(list)
    for row in raw:
        weight = 1.0
        for key in ("relevance", "confidence", "novelty", "source_reliability"):
            weight *= float(row[key] if row[key] is not None else 1.0)
        symbol = row["product_code"]
        numer[symbol] += float(row["sentiment"]) * weight
        denom[symbol] += abs(weight)
        if row["event_type"] and len(events[symbol]) < 3:
            events[symbol].append(row["event_type"])
    aggregates = {symbol: numer[symbol] / denom[symbol] for symbol in numer if denom[symbol]}
    return aggregates, events


def apply_results(args: argparse.Namespace) -> None:
    db_path = Path(args.db)
    results_path = Path(args.results)
    summary_path = Path(args.summary_json)
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    batch_id, model_from_file, cutoff_from_file, raw_results = load_results(results_path)
    model_identity = args.model_identity or model_from_file or "codex-host-agent"
    cutoff = args.cutoff or cutoff_from_file
    if not cutoff:
        raise SystemExit("A cutoff is required, either in results JSON or --cutoff.")
    batch_id = args.batch_id or batch_id or f"{args.date}-agent-001"
    created_at = now_iso()

    results = [validate_result(row) for row in raw_results]
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        for row in results:
            conn.execute(
                """
                insert into sentiment_result(
                  batch_id, provider, news_id, product_code, sentiment, relevance, confidence,
                  event_type, impact_horizon, novelty, source_reliability, rationale,
                  model_identity, data_cutoff, created_at
                )
                values (?, 'agent', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                on conflict(news_id, product_code, provider, model_identity, data_cutoff) do update set
                  sentiment=excluded.sentiment, relevance=excluded.relevance, confidence=excluded.confidence,
                  event_type=excluded.event_type, impact_horizon=excluded.impact_horizon,
                  novelty=excluded.novelty, source_reliability=excluded.source_reliability,
                  rationale=excluded.rationale, created_at=excluded.created_at
                """,
                (
                    batch_id,
                    row["news_id"],
                    row["product_code"],
                    row["sentiment"],
                    row["relevance"],
                    row["confidence"],
                    row["event_type"],
                    row["impact_horizon"],
                    row["novelty"],
                    row["source_reliability"],
                    row["rationale"],
                    model_identity,
                    cutoff,
                    created_at,
                ),
            )

        aggregates, events = aggregate_sentiment(conn, "agent", model_identity, cutoff)
        baseline = rows(
            conn,
            """
            select *
            from price_forecast
            where trade_date=? and model_identity='baseline-yfinance-local-v1'
            """,
            (args.date,),
        )
        for row in baseline:
            symbol = row["symbol"]
            score = aggregates.get(symbol)
            base_ret = clean_float(row["expected_return"]) or 0.0
            base_prob = clean_float(row["probability_up"]) if row["probability_up"] is not None else 0.5
            base_conf = clean_float(row["confidence"]) if row["confidence"] is not None else 0.45
            vol = clean_float(row["volatility"]) or 0.02
            if score is None:
                expected = base_ret
                probability = base_prob
                confidence = min(base_conf, 0.52)
                explanation = "No mapped agent sentiment; yfinance baseline retained with confidence capped."
            else:
                expected = base_ret + (score * args.sentiment_return_scale)
                probability = clamp(base_prob + score * args.sentiment_probability_scale, 0.05, 0.95)
                confidence = clamp((base_conf * 0.55) + 0.30 + min(abs(score), 0.5) * 0.20, 0.25, 0.88)
                explanation = f"Agent sentiment aggregate={score:+.3f}; key events: {', '.join(events.get(symbol, []))}."
            conn.execute(
                """
                insert into price_forecast(
                  trade_date, symbol, model_identity, probability_up, expected_return,
                  expected_range_low, expected_range_high, volatility, confidence,
                  explanation, data_cutoff
                )
                values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                on conflict(trade_date, symbol, model_identity, data_cutoff) do update set
                  probability_up=excluded.probability_up,
                  expected_return=excluded.expected_return,
                  expected_range_low=excluded.expected_range_low,
                  expected_range_high=excluded.expected_range_high,
                  volatility=excluded.volatility,
                  confidence=excluded.confidence,
                  explanation=excluded.explanation
                """,
                (
                    args.date,
                    symbol,
                    args.forecast_model,
                    probability,
                    expected,
                    expected - 1.5 * vol,
                    expected + 1.5 * vol,
                    vol,
                    confidence,
                    explanation,
                    cutoff,
                ),
            )
        conn.commit()

    summary = {
        "batch_id": batch_id,
        "provider": "agent",
        "model_identity": model_identity,
        "agent_forecast_model": args.forecast_model,
        "data_cutoff": cutoff,
        "created_at": created_at,
        "sentiment_rows": len(results),
        "aggregates": aggregates,
        "notes": [
            "Host-agent sentiment only; no external model API called.",
            "Yahoo futures and ETF symbols are global yfinance instruments or proxies, not Chinese exchange-native contracts.",
        ],
    }
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"summary": str(summary_path), "sentiment_rows": len(results), "forecasts_model": args.forecast_model}, ensure_ascii=False))


def source_rows(conn: sqlite3.Connection) -> list[tuple[str, int]]:
    if not table_exists(conn, "news_raw"):
        return []
    result = rows(
        conn,
        """
        select coalesce(source, 'unknown') as source, count(*) as count
        from news_raw
        group by coalesce(source, 'unknown')
        order by count desc, source
        """,
    )
    return [(str(row["source"]), int(row["count"])) for row in result]


def load_summary(path: Path | None) -> dict[str, Any]:
    if not path or not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def format_source_counts(counts: list[tuple[str, int]]) -> str:
    if not counts:
        return "无新闻来源计数"
    return "；".join(f"{source}: {count}" for source, count in counts)


def build_data_source_section(args: argparse.Namespace) -> str:
    db_path = Path(args.db)
    summary = load_summary(Path(args.summary_json) if args.summary_json else None)
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        latest_market_date = scalar(conn, "select max(trade_date) from futures_daily")
        market_symbols = scalar(conn, "select count(distinct symbol) from futures_daily") or 0
        universe = scalar(conn, "select count(*) from universe_snapshot where trade_date=?", (args.date,)) or 0
        option_contracts = scalar(conn, "select count(*) from options_daily") or 0
        option_underlyings = scalar(conn, "select count(distinct underlying) from options_daily") or 0
        active_options = scalar(conn, "select count(*) from active_option_snapshot") or 0
        news_total = scalar(conn, "select count(*) from news_raw") or 0
        news_sources = source_rows(conn)
        mappings = scalar(conn, "select count(*) from news_instrument_map") or 0
        sentiment_rows = scalar(conn, "select count(*) from sentiment_result") or 0
        agent_forecasts = scalar(
            conn,
            "select count(*) from price_forecast where trade_date=? and model_identity<>?",
            (args.date, "baseline-yfinance-local-v1"),
        ) or 0
        forecast_models = rows(
            conn,
            """
            select model_identity, count(*) as count
            from price_forecast
            where trade_date=?
            group by model_identity
            order by model_identity
            """,
            (args.date,),
        )

    tools = summary.get("jin10_tools_used") or []
    if isinstance(tools, list) and tools:
        jin10_tools = "、".join(str(tool) for tool in tools)
    else:
        jin10_tools = "未记录"
    jin10_used = summary.get("jin10_mcp_used")
    if jin10_used is True:
        jin10_status = "成功使用"
    elif jin10_used is False:
        jin10_status = "未使用或不可用"
    else:
        jin10_status = "未在摘要中显式记录"

    forecast_text = "；".join(f"{row['model_identity']}: {row['count']}" for row in forecast_models) or "无预测记录"
    brief = Path(args.baseline_brief).name if args.baseline_brief else "未提供"
    cutoff = args.cutoff or summary.get("data_cutoff") or "未记录"

    return "\n".join(
        [
            "## 数据来源标注",
            "",
            "| 数据域 | 来源 | 入库表/文件 | 覆盖 | 标注 |",
            "|---|---|---|---:|---|",
            f"| 行情日线 | yfinance | `futures_daily`、`universe_snapshot`、`{brief}` | 最新日线 {latest_market_date or '未知'}；{market_symbols} 个行情符号；本日 universe {universe} | Yahoo 全球期货/ETF 代理，不是中国交易所原生主力合约 |",
            f"| 期权链 | yfinance option_chain | `options_daily`、`active_option_snapshot` | {option_contracts} 条期权；{option_underlyings} 个标的；活跃快照 {active_options} | 以 ETF/ETN 代理期权为主，不等同于境内商品原生期权 |",
            f"| 新闻快讯 | Jin10 MCP 优先；yfinance ticker news 作为补充/回退 | `news_raw`、`news_instrument_map` | 新闻 {news_total} 条；映射 {mappings} 条；{format_source_counts(news_sources)} | Jin10 状态：{jin10_status}；工具：{jin10_tools} |",
            f"| 财经日历 | Jin10 MCP `list_calendar` | `news_raw` 中 `jin10_calendar` 记录及 sentiment summary | 截止 {cutoff} | 日历事件只作为事件风险输入，未公布数据不当作已发生结果 |",
            f"| 情绪分析 | Codex host agent | `sentiment_result`、`{Path(args.summary_json).name if args.summary_json else 'summary json 未提供'}` | {sentiment_rows} 条 agent 情绪 | `AI_SENTIMENT_PROVIDER=agent`；未调用 OpenAI API、Claude API 或其他外部模型 API |",
            f"| 方向预测 | 本地 yfinance 基线 + agent 情绪调整 | `price_forecast` | {forecast_text}；agent forecast {agent_forecasts} 条 | 研究分析信号，不构成交易指令 |",
            "",
        ]
    )


def upsert_section(text: str, section: str, heading: str, before_headings: list[str]) -> str:
    lines = text.splitlines()
    start = next((idx for idx, line in enumerate(lines) if line.strip() == heading), None)
    section_lines = section.rstrip("\n").splitlines()
    if start is not None:
        end = len(lines)
        for idx in range(start + 1, len(lines)):
            if lines[idx].startswith("## "):
                end = idx
                break
        return "\n".join(lines[:start] + section_lines + [""] + lines[end:]).rstrip() + "\n"

    insert_at = None
    for target in before_headings:
        insert_at = next((idx for idx, line in enumerate(lines) if line.strip() == target), None)
        if insert_at is not None:
            break
    if insert_at is None:
        return text.rstrip() + "\n\n" + section.rstrip() + "\n"
    return "\n".join(lines[:insert_at] + section_lines + [""] + lines[insert_at:]).rstrip() + "\n"


def annotate_sources(args: argparse.Namespace) -> None:
    report_path = Path(args.report)
    if not report_path.exists():
        raise SystemExit(f"Report not found: {report_path}")
    section = build_data_source_section(args)
    text = report_path.read_text(encoding="utf-8")
    updated = upsert_section(
        text,
        section,
        "## 数据来源标注",
        ["## 数据质量与限制", "## 鏁版嵁璐ㄩ噺涓庨檺鍒?", "## 文件", "## 鏂囦欢"],
    )
    report_path.write_text(updated, encoding="utf-8")
    print(json.dumps({"report": str(report_path), "section": "数据来源标注"}, ensure_ascii=False))


def verify(args: argparse.Namespace) -> None:
    report_path = Path(args.report)
    db_path = Path(args.db)
    text = report_path.read_text(encoding="utf-8") if report_path.exists() else ""
    required_sections = [
        "## 观点速览",
        "## 覆盖摘要",
        "## Agent 情绪聚合",
        "## Agent 调整后方向预测",
        "## 期权观察",
        "## 数据来源标注",
        "## 数据质量与限制",
    ]
    missing_sections = [section for section in required_sections if section not in text]
    view_lines = []
    in_views = False
    for line in text.splitlines():
        if line.strip() == "## 观点速览":
            in_views = True
            continue
        if in_views and line.startswith("## "):
            break
        if in_views and line.startswith("- "):
            view_lines.append(line)
    bad_view_lines = [line for line in view_lines if not line.startswith("- **") or "：**" not in line]

    with sqlite3.connect(db_path) as conn:
        counts = {
            "universe": scalar(conn, "select count(*) from universe_snapshot where trade_date=?", (args.date,)) or 0,
            "options": scalar(conn, "select count(*) from options_daily") or 0,
            "option_underlyings": scalar(conn, "select count(distinct underlying) from options_daily") or 0,
            "news": scalar(conn, "select count(*) from news_raw") or 0,
            "sentiment": scalar(conn, "select count(*) from sentiment_result") or 0,
            "agent_forecasts": scalar(conn, "select count(*) from price_forecast where trade_date=? and model_identity<>?", (args.date, "baseline-yfinance-local-v1")) or 0,
            "latest_market_date": scalar(conn, "select max(trade_date) from futures_daily") or None,
        }
    ok = not missing_sections and not bad_view_lines and counts["universe"] > 0
    print(
        json.dumps(
            {
                "ok": ok,
                "missing_sections": missing_sections,
                "bad_view_lines": bad_view_lines,
                "counts": counts,
                "report": str(report_path),
                "db": str(db_path),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    if not ok:
        raise SystemExit(1)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Agent-native sentiment helper for commodity derivative reports.")
    sub = parser.add_subparsers(dest="command", required=True)

    pending = sub.add_parser("pending", help="Create a pending sentiment batch JSON from SQLite news mappings.")
    pending.add_argument("--date", required=True)
    pending.add_argument("--db", required=True)
    pending.add_argument("--out", required=True)
    pending.add_argument("--template-out", default=None)
    pending.add_argument("--cutoff", required=True)
    pending.add_argument("--max-items", type=int, default=120)
    pending.add_argument("--model-identity", default="codex-host-agent")
    pending.set_defaults(func=make_pending)

    apply = sub.add_parser("apply", help="Apply host-agent sentiment results and update forecasts.")
    apply.add_argument("--date", required=True)
    apply.add_argument("--db", required=True)
    apply.add_argument("--results", required=True)
    apply.add_argument("--summary-json", required=True)
    apply.add_argument("--cutoff", default=None)
    apply.add_argument("--batch-id", default=None)
    apply.add_argument("--model-identity", default=None)
    apply.add_argument("--forecast-model", default="agent-codex-yfinance-v1")
    apply.add_argument("--sentiment-return-scale", type=float, default=0.025)
    apply.add_argument("--sentiment-probability-scale", type=float, default=0.18)
    apply.set_defaults(func=apply_results)

    verify_cmd = sub.add_parser("verify", help="Verify report structure and key SQLite counts.")
    verify_cmd.add_argument("--date", required=True)
    verify_cmd.add_argument("--db", required=True)
    verify_cmd.add_argument("--report", required=True)
    verify_cmd.set_defaults(func=verify)

    datasource = sub.add_parser("datasource", help="Add or refresh the data source annotation section in a Markdown report.")
    datasource.add_argument("--date", required=True)
    datasource.add_argument("--db", required=True)
    datasource.add_argument("--report", required=True)
    datasource.add_argument("--summary-json", default=None)
    datasource.add_argument("--baseline-brief", default=None)
    datasource.add_argument("--cutoff", default=None)
    datasource.set_defaults(func=annotate_sources)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    args.func(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
