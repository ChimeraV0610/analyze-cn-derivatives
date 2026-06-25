#!/usr/bin/env python3
"""Render a deterministic commodity derivatives daily report from SQLite."""

from __future__ import annotations

import argparse
import json
import math
import re
import sqlite3
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any


PRODUCT_ZH = {
    "GOLD": "黄金",
    "SILVER": "白银",
    "COPPER": "铜",
    "WTI": "WTI原油",
    "BRENT": "Brent原油",
    "NATGAS": "天然气",
    "HEATOIL": "取暖油",
    "RBOB": "汽油",
    "CORN": "玉米",
    "WHEAT": "小麦",
    "SOYBEAN": "大豆",
    "SOYMEAL": "豆粕",
    "SOYOIL": "豆油",
    "COTTON": "棉花",
    "COFFEE": "咖啡",
    "SUGAR": "糖",
    "COCOA": "可可",
    "ORANGEJUICE": "橙汁",
    "PALLADIUM": "钯金",
    "PLATINUM": "铂金",
    "LIVECATTLE": "活牛",
    "LEANHOGS": "瘦肉猪",
    "FEEDERCATTLE": "育肥牛",
    "AGRICULTURE": "农业篮子",
    "LIVESTOCK": "畜牧篮子",
}

GROUP_ZH = {
    "precious": "贵金属",
    "energy": "油气能源",
    "industrial": "有色金属",
    "agriculture": "农产品",
    "livestock": "畜牧品种",
    "other": "其他商品",
}

PRODUCT_GROUP = {
    "GOLD": "precious",
    "SILVER": "precious",
    "PALLADIUM": "precious",
    "PLATINUM": "precious",
    "WTI": "energy",
    "BRENT": "energy",
    "NATGAS": "energy",
    "HEATOIL": "energy",
    "RBOB": "energy",
    "COPPER": "industrial",
    "CORN": "agriculture",
    "WHEAT": "agriculture",
    "SOYBEAN": "agriculture",
    "SOYMEAL": "agriculture",
    "SOYOIL": "agriculture",
    "COTTON": "agriculture",
    "COFFEE": "agriculture",
    "SUGAR": "agriculture",
    "COCOA": "agriculture",
    "ORANGEJUICE": "agriculture",
    "AGRICULTURE": "agriculture",
    "LIVECATTLE": "livestock",
    "LEANHOGS": "livestock",
    "FEEDERCATTLE": "livestock",
    "LIVESTOCK": "livestock",
}

EVENT_ZH = {
    "macro_hawkish_deleveraging": "鹰派宏观与去杠杆压力",
    "macro_hawkish": "鹰派宏观压力",
    "rate_expectation_pushback": "降息预期回落",
    "price_breakdown": "价格跌破关键位",
    "geopolitical_premium_unwind": "地缘溢价回吐",
    "supply_recovery": "供应恢复",
    "supply_surplus": "供应宽松",
    "inventory": "库存扰动",
    "weather_risk": "天气风险",
}


@dataclass
class Forecast:
    symbol: str
    product: str
    model_identity: str
    probability_up: float | None
    expected_return: float | None
    expected_range_low: float | None
    expected_range_high: float | None
    volatility: float | None
    confidence: float | None
    explanation: str
    data_cutoff: str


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


def pct(value: float | None, digits: int = 1, signed: bool = False) -> str:
    if value is None:
        return "-"
    sign = "+" if signed and value > 0 else ""
    return f"{sign}{value * 100:.{digits}f}%"


def num(value: float | None, digits: int = 3, signed: bool = False) -> str:
    if value is None:
        return "-"
    sign = "+" if signed and value > 0 else ""
    return f"{sign}{value:.{digits}f}"


def comma(value: float | int | None) -> str:
    if value is None:
        return "-"
    return f"{float(value):,.0f}"


def fmt_date(value: str) -> str:
    text = str(value)
    if len(text) == 8 and text.isdigit():
        return f"{text[:4]}-{text[4:6]}-{text[6:]}"
    return text


def table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "select 1 from sqlite_master where type='table' and name=?",
        (name,),
    ).fetchone()
    return row is not None


def scalar(conn: sqlite3.Connection, sql: str, params: tuple[Any, ...] = ()) -> Any:
    try:
        row = conn.execute(sql, params).fetchone()
    except sqlite3.Error:
        return None
    if row is None:
        return None
    return row[0]


def rows(conn: sqlite3.Connection, sql: str, params: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
    try:
        return list(conn.execute(sql, params))
    except sqlite3.Error:
        return []


def load_json(path: str | None) -> dict[str, Any]:
    if not path:
        return {}
    file_path = Path(path)
    if not file_path.exists():
        return {}
    return json.loads(file_path.read_text(encoding="utf-8"))


def product_name(product: str | None) -> str:
    if not product:
        return "-"
    return PRODUCT_ZH.get(product, product)


def group_for_product(product: str | None) -> str:
    return PRODUCT_GROUP.get(product or "", "other")


def direction_word(score: float | None) -> str:
    if score is None:
        return "中性"
    if score >= 0.08:
        return "偏多"
    if score <= -0.08:
        return "偏空"
    return "中性"


def symbol_label(symbol: str, product: str | None = None) -> str:
    if product:
        return f"{symbol} {product_name(product)}"
    return symbol


def load_products(conn: sqlite3.Connection, trade_date: str) -> dict[str, str]:
    products: dict[str, str] = {}
    if table_exists(conn, "instrument_master"):
        for row in rows(conn, "select symbol, product from instrument_master"):
            products[row["symbol"]] = row["product"]
    if table_exists(conn, "universe_snapshot"):
        for row in rows(
            conn,
            "select symbol, product from universe_snapshot where trade_date=?",
            (trade_date,),
        ):
            products[row["symbol"]] = row["product"]
    return products


def load_forecasts(conn: sqlite3.Connection, trade_date: str, products: dict[str, str]) -> list[Forecast]:
    if not table_exists(conn, "price_forecast"):
        return []
    raw = rows(
        conn,
        """
        select *
        from price_forecast
        where trade_date=?
        order by symbol,
          case when model_identity='baseline-yfinance-local-v1' then 1 else 0 end,
          data_cutoff desc
        """,
        (trade_date,),
    )
    chosen: dict[str, sqlite3.Row] = {}
    for row in raw:
        chosen.setdefault(row["symbol"], row)
    forecasts = [
        Forecast(
            symbol=row["symbol"],
            product=products.get(row["symbol"], ""),
            model_identity=row["model_identity"],
            probability_up=clean_float(row["probability_up"]),
            expected_return=clean_float(row["expected_return"]),
            expected_range_low=clean_float(row["expected_range_low"]),
            expected_range_high=clean_float(row["expected_range_high"]),
            volatility=clean_float(row["volatility"]),
            confidence=clean_float(row["confidence"]),
            explanation=row["explanation"] or "",
            data_cutoff=row["data_cutoff"] or "",
        )
        for row in chosen.values()
    ]
    forecasts.sort(key=lambda item: item.expected_return if item.expected_return is not None else -999.0, reverse=True)
    return forecasts


def load_sentiment_aggregates(
    conn: sqlite3.Connection,
    sentiment_json: dict[str, Any],
) -> dict[str, float]:
    aggregates = sentiment_json.get("aggregates")
    if isinstance(aggregates, dict):
        return {str(k): float(v) for k, v in aggregates.items() if clean_float(v) is not None}

    if not table_exists(conn, "sentiment_result"):
        return {}
    output: dict[str, float] = {}
    raw = rows(
        conn,
        """
        select product_code,
          sum(sentiment * coalesce(relevance, 1) * coalesce(confidence, 1) *
              coalesce(novelty, 1) * coalesce(source_reliability, 1)) as weighted_sum,
          sum(abs(coalesce(relevance, 1) * coalesce(confidence, 1) *
              coalesce(novelty, 1) * coalesce(source_reliability, 1))) as weight_sum
        from sentiment_result
        group by product_code
        """,
    )
    for row in raw:
        weight = clean_float(row["weight_sum"])
        value = clean_float(row["weighted_sum"])
        if row["product_code"] and weight:
            output[row["product_code"]] = float(value or 0.0) / weight
    return output


def load_sentiment_drivers(conn: sqlite3.Connection) -> dict[str, list[str]]:
    if not table_exists(conn, "sentiment_result"):
        return {}
    output: dict[str, list[str]] = defaultdict(list)
    raw = rows(
        conn,
        """
        select s.product_code, s.event_type, s.rationale, n.title
        from sentiment_result s
        left join news_raw n on n.news_id=s.news_id
        order by abs(coalesce(s.sentiment, 0) * coalesce(s.relevance, 1) * coalesce(s.confidence, 1)) desc
        limit 200
        """,
    )
    for row in raw:
        symbol = row["product_code"]
        if not symbol:
            continue
        reason = row["event_type"] or row["title"] or row["rationale"]
        if not reason:
            continue
        reason = translate_event_text(str(reason).strip().replace("\n", " "))
        if reason and reason not in output[symbol]:
            output[symbol].append(reason[:80])
    return output


def translate_event_text(text: str) -> str:
    output = text
    for key, value in EVENT_ZH.items():
        output = output.replace(key, value)
    return output


def readable_explanation(text: str) -> str:
    if not text:
        return "-"
    translated = translate_event_text(text)
    if translated.startswith("No mapped Jin10 agent sentiment"):
        return "未映射到高置信 Jin10 情绪，沿用 yfinance 基线并下调置信度。"
    match = re.match(r"Agent sentiment aggregate=([+-]?[0-9.]+); key events?: (.*)\.", translated)
    if match:
        score, events = match.groups()
        return f"Agent 情绪聚合 {score}，关键事件：{events.replace(', ', '、')}。"
    return translated


def latest_market_dates(conn: sqlite3.Connection) -> str:
    if not table_exists(conn, "futures_daily"):
        return "-"
    value = scalar(conn, "select max(trade_date) from futures_daily")
    return fmt_date(value or "-")


def coverage(conn: sqlite3.Connection, trade_date: str, sentiment_json: dict[str, Any]) -> dict[str, Any]:
    return {
        "universe": scalar(conn, "select count(*) from universe_snapshot where trade_date=?", (trade_date,)) or 0,
        "options": scalar(conn, "select count(*) from active_option_snapshot where trade_date=?", (trade_date,)) or 0,
        "news": scalar(conn, "select count(*) from news_raw") or 0,
        "mapped_news": scalar(conn, "select count(*) from news_instrument_map") or 0,
        "sentiment": sentiment_json.get("sentiment_rows")
        or scalar(conn, "select count(*) from sentiment_result")
        or 0,
        "latest_market_date": latest_market_dates(conn),
    }


def group_stats(
    forecasts: list[Forecast],
    aggregates: dict[str, float],
) -> dict[str, dict[str, Any]]:
    grouped: dict[str, dict[str, Any]] = defaultdict(lambda: {"symbols": [], "sentiments": [], "returns": [], "vols": []})
    for item in forecasts:
        group = group_for_product(item.product)
        grouped[group]["symbols"].append(item)
        if item.expected_return is not None:
            grouped[group]["returns"].append(item.expected_return)
        if item.volatility is not None:
            grouped[group]["vols"].append(item.volatility)
        if item.symbol in aggregates:
            grouped[group]["sentiments"].append(aggregates[item.symbol])
    for stat in grouped.values():
        stat["avg_sentiment"] = sum(stat["sentiments"]) / len(stat["sentiments"]) if stat["sentiments"] else None
        stat["avg_return"] = sum(stat["returns"]) / len(stat["returns"]) if stat["returns"] else None
        stat["avg_vol"] = sum(stat["vols"]) / len(stat["vols"]) if stat["vols"] else None
    return grouped


def summarize_drivers(symbols: list[str], drivers: dict[str, list[str]], limit: int = 3) -> str:
    selected: list[str] = []
    for symbol in symbols:
        for reason in drivers.get(symbol, []):
            if reason not in selected:
                selected.append(reason)
            if len(selected) >= limit:
                break
        if len(selected) >= limit:
            break
    return "；".join(selected) if selected else "暂无高置信新闻驱动，主要参考行情和波动率基线。"


def build_view_bullets(
    forecasts: list[Forecast],
    aggregates: dict[str, float],
    drivers: dict[str, list[str]],
    stats: dict[str, dict[str, Any]],
    cov: dict[str, Any],
) -> list[str]:
    bullets: list[str] = []
    ranked_groups = sorted(
        stats.items(),
        key=lambda item: item[1]["avg_sentiment"] if item[1]["avg_sentiment"] is not None else item[1]["avg_return"] or 0.0,
    )
    bearish_group = ranked_groups[0] if ranked_groups else None
    bullish_group = ranked_groups[-1] if ranked_groups else None

    if bearish_group:
        group, stat = bearish_group
        symbols = [item.symbol for item in stat["symbols"]]
        score = stat["avg_sentiment"] if stat["avg_sentiment"] is not None else stat["avg_return"]
        detail = summarize_drivers(symbols, drivers)
        bullets.append(
            f"- **{GROUP_ZH.get(group, group)}{direction_word(score)}：** "
            f"情绪聚合 {num(score, 3, signed=True)}，平均预期收益 {pct(stat['avg_return'], 1, signed=True)}。"
            f"主要依据是：{detail}"
        )

    if bullish_group and bullish_group != bearish_group:
        group, stat = bullish_group
        symbols = [item.symbol for item in stat["symbols"]]
        score = stat["avg_sentiment"] if stat["avg_sentiment"] is not None else stat["avg_return"]
        detail = summarize_drivers(symbols, drivers)
        bullets.append(
            f"- **{GROUP_ZH.get(group, group)}{direction_word(score)}：** "
            f"情绪聚合 {num(score, 3, signed=True)}，平均预期收益 {pct(stat['avg_return'], 1, signed=True)}。"
            f"主要依据是：{detail}"
        )

    bearish = [item for item in sorted(forecasts, key=lambda row: row.expected_return if row.expected_return is not None else 999.0) if item_has_value(item.expected_return)]
    bullish = [item for item in forecasts if item_has_value(item.expected_return)]
    if bullish:
        top = bullish[0]
        bullets.append(
            f"- **最强上行候选：** {symbol_label(top.symbol, top.product)} 预期收益 {pct(top.expected_return, 1, signed=True)}，"
            f"上行概率 {pct(top.probability_up, 1)}，置信度 {pct(top.confidence, 1)}。{readable_explanation(top.explanation)}"
        )
    if bearish:
        bottom = bearish[0]
        bullets.append(
            f"- **最强下行候选：** {symbol_label(bottom.symbol, bottom.product)} 预期收益 {pct(bottom.expected_return, 1, signed=True)}，"
            f"上行概率 {pct(bottom.probability_up, 1)}，置信度 {pct(bottom.confidence, 1)}。{readable_explanation(bottom.explanation)}"
        )

    volatile = sorted(
        [item for item in forecasts if item.volatility is not None],
        key=lambda row: row.volatility or 0.0,
        reverse=True,
    )
    if volatile:
        names = "、".join(symbol_label(item.symbol, item.product) for item in volatile[:3])
        bullets.append(
            f"- **波动优先关注：** {names} 的预测波动率居前。"
            "这些品种适合放在风险监控和期权观察列表前列，而不是只看方向概率。"
        )

    bullets.append(
        f"- **覆盖边界明确：** 本次覆盖 {cov['universe']} 个 yfinance 商品期货/ETF代理、"
        f"{cov['options']} 条活跃期权、{cov['news']} 条新闻、{cov['sentiment']} 条 agent 情绪。"
        "yfinance 不能等同于中国交易所主力合约和原生期权数据。"
    )
    return bullets


def item_has_value(value: float | None) -> bool:
    return value is not None and not math.isnan(value)


def forecast_table(forecasts: list[Forecast], limit: int = 12) -> list[str]:
    lines = [
        "| 排名 | 品种 | 方向概率 | 预期收益 | 预期区间 | 波动 | 置信度 | 模型 | 关键理由 |",
        "|---:|---|---:|---:|---:|---:|---:|---|---|",
    ]
    ranked = sorted(
        forecasts,
        key=lambda row: abs(row.expected_return or 0.0),
        reverse=True,
    )[:limit]
    for idx, row in enumerate(ranked, 1):
        lines.append(
            f"| {idx} | {symbol_label(row.symbol, row.product)} | 上行 {pct(row.probability_up, 1)} | "
            f"{pct(row.expected_return, 1, signed=True)} | {pct(row.expected_range_low, 1, signed=True)} / {pct(row.expected_range_high, 1, signed=True)} | "
            f"{pct(row.volatility, 1)} | {pct(row.confidence, 1)} | {row.model_identity} | {readable_explanation(row.explanation)[:120]} |"
        )
    return lines


def sentiment_table(
    aggregates: dict[str, float],
    products: dict[str, str],
    drivers: dict[str, list[str]],
    limit: int = 12,
) -> list[str]:
    lines = [
        "| 品种 | 情绪聚合 | 判断 | 主要驱动 |",
        "|---|---:|---|---|",
    ]
    ranked = sorted(aggregates.items(), key=lambda item: abs(item[1]), reverse=True)[:limit]
    for symbol, value in ranked:
        reason = summarize_drivers([symbol], drivers, 2)
        lines.append(
            f"| {symbol_label(symbol, products.get(symbol))} | {num(value, 3, signed=True)} | {direction_word(value)} | {reason} |"
        )
    if not ranked:
        lines.append("| - | - | - | 未发现结构化情绪结果。 |")
    return lines


def options_table(conn: sqlite3.Connection, trade_date: str, products: dict[str, str], limit: int = 10) -> list[str]:
    lines = [
        "| 标的 | 合约数 | 成交量合计 | 持仓合计 | 平均隐波 | 说明 |",
        "|---|---:|---:|---:|---:|---|",
    ]
    if not table_exists(conn, "options_daily"):
        lines.append("| - | - | - | - | - | 未发现期权表。 |")
        return lines
    raw = rows(
        conn,
        """
        select underlying,
          count(*) as contracts,
          sum(coalesce(volume, 0)) as volume_sum,
          sum(coalesce(open_interest, 0)) as oi_sum,
          avg(implied_volatility) as avg_iv,
          max(is_proxy) as is_proxy
        from options_daily
        where trade_date=?
        group by underlying
        order by contracts desc, volume_sum desc
        limit ?
        """,
        (trade_date, limit),
    )
    for row in raw:
        underlying = row["underlying"]
        note = "ETF/ETN 期权代理" if row["is_proxy"] else "原生或直接期权链"
        lines.append(
            f"| {symbol_label(underlying, products.get(underlying))} | {row['contracts']} | "
            f"{comma(row['volume_sum'])} | {comma(row['oi_sum'])} | {pct(clean_float(row['avg_iv']), 1)} | {note} |"
        )
    if not raw:
        lines.append("| - | - | - | - | - | 未抓到活跃期权链。 |")
    return lines


def group_analysis(
    stats: dict[str, dict[str, Any]],
    drivers: dict[str, list[str]],
) -> list[str]:
    lines: list[str] = []
    order = ["energy", "precious", "industrial", "agriculture", "livestock", "other"]
    for group in order:
        stat = stats.get(group)
        if not stat:
            continue
        symbols = [item.symbol for item in stat["symbols"][:8]]
        detail = summarize_drivers(symbols, drivers)
        lines.append(
            f"- **{GROUP_ZH.get(group, group)}：** "
            f"情绪 {num(stat['avg_sentiment'], 3, signed=True)}，平均预期收益 {pct(stat['avg_return'], 1, signed=True)}，"
            f"平均波动 {pct(stat['avg_vol'], 1)}。主要依据：{detail}"
        )
    return lines


def render(args: argparse.Namespace) -> str:
    db_path = Path(args.db)
    sentiment_json = load_json(args.sentiment_json)
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        products = load_products(conn, args.date)
        forecasts = load_forecasts(conn, args.date, products)
        aggregates = load_sentiment_aggregates(conn, sentiment_json)
        drivers = load_sentiment_drivers(conn)
        cov = coverage(conn, args.date, sentiment_json)
        stats = group_stats(forecasts, aggregates)

        cutoff = args.cutoff or sentiment_json.get("data_cutoff") or (
            forecasts[0].data_cutoff if forecasts else "-"
        )
        model = sentiment_json.get("agent_forecast_model") or (
            forecasts[0].model_identity if forecasts else "-"
        )
        created_at = sentiment_json.get("created_at") or "-"

        lines = [
            f"# 商品衍生品日报 - {fmt_date(args.date)}",
            "",
            f"数据截止：{cutoff}  ",
            "模式：AI_SENTIMENT_PROVIDER=agent  ",
            "行情/期权：yfinance + SQLite  ",
            "新闻/日历：Jin10 MCP 优先，yfinance news 备用  ",
            f"模型：{model}  ",
            "用途：研究分析，不构成交易指令",
            "",
            "## 观点速览",
            "",
            *build_view_bullets(forecasts, aggregates, drivers, stats, cov),
            "",
            "## 今日主线",
            "",
            *group_analysis(stats, drivers),
            "",
            "## 覆盖摘要",
            "",
            f"- yfinance universe：{cov['universe']} 个商品期货/ETF代理；最新可用日线：{cov['latest_market_date']}。",
            f"- 活跃期权：{cov['options']} 条；新闻：{cov['news']} 条；新闻-品种映射：{cov['mapped_news']} 条；agent 情绪：{cov['sentiment']} 条。",
            f"- Agent 情绪批次：{sentiment_json.get('batch_id', '-')}；创建时间：{created_at}。",
            "",
            "## Agent 情绪聚合",
            "",
            *sentiment_table(aggregates, products, drivers),
            "",
            "## Agent 调整后方向预测",
            "",
            *forecast_table(forecasts),
            "",
            "## 期权观察",
            "",
            "活跃期权链以 ETF/ETN 代理为主，不能直接等同于交易所原生商品期权。",
            "",
            *options_table(conn, args.date, products),
            "",
            "## 数据质量与限制",
            "",
            "- yfinance 不提供中国境内期货/期权的完整主力、结算价、持仓和交易所合约主数据；本报告使用 Yahoo 全球期货和 ETF/ETN 代理。",
            "- 预测是研究信号，依赖新闻情绪、近期收益、波动率和可得期权链；缺失字段会降低可解释性。",
            "- 若当前会话没有 Jin10 MCP、数据库 MCP 或消息 MCP，新闻覆盖、写回和发送能力会降级到本地 SQLite/文件输出。",
            "",
            "## 文件",
            "",
            f"- SQLite 数据库：`{args.db}`",
        ]
        if args.sentiment_json:
            lines.append(f"- Agent 情绪摘要：`{args.sentiment_json}`")
        if args.baseline_brief:
            lines.append(f"- yfinance 基线 brief：`{args.baseline_brief}`")
        lines.append(f"- 本日报：`{args.out}`")
        return "\n".join(lines) + "\n"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Render a deterministic commodity derivatives Markdown report.")
    parser.add_argument("--date", required=True, help="Trading date as YYYYMMDD.")
    parser.add_argument("--db", required=True, help="SQLite database path.")
    parser.add_argument("--out", required=True, help="Markdown report output path.")
    parser.add_argument("--sentiment-json", default=None, help="Optional agent sentiment summary JSON.")
    parser.add_argument("--baseline-brief", default=None, help="Optional yfinance baseline brief path.")
    parser.add_argument("--cutoff", default=None, help="Optional explicit data cutoff.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output = render(args)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(output, encoding="utf-8")
    print(f"report={out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
