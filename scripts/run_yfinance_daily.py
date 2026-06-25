#!/usr/bin/env python3
"""Fetch yfinance commodity derivatives data into SQLite and raw JSON."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sqlite3
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None


FUTURES = [
    ("GC=F", "GOLD", "future", False),
    ("SI=F", "SILVER", "future", False),
    ("HG=F", "COPPER", "future", False),
    ("CL=F", "WTI", "future", False),
    ("BZ=F", "BRENT", "future", False),
    ("NG=F", "NATGAS", "future", False),
    ("HO=F", "HEATOIL", "future", False),
    ("RB=F", "RBOB", "future", False),
    ("ZC=F", "CORN", "future", False),
    ("ZW=F", "WHEAT", "future", False),
    ("ZS=F", "SOYBEAN", "future", False),
    ("ZM=F", "SOYMEAL", "future", False),
    ("ZL=F", "SOYOIL", "future", False),
    ("CT=F", "COTTON", "future", False),
    ("KC=F", "COFFEE", "future", False),
    ("SB=F", "SUGAR", "future", False),
    ("CC=F", "COCOA", "future", False),
    ("OJ=F", "ORANGEJUICE", "future", False),
    ("PA=F", "PALLADIUM", "future", False),
    ("PL=F", "PLATINUM", "future", False),
    ("LE=F", "LIVECATTLE", "future", False),
    ("HE=F", "LEANHOGS", "future", False),
    ("GF=F", "FEEDERCATTLE", "future", False),
]

PROXIES = [
    ("GLD", "GOLD", "etf_option_proxy", True),
    ("SLV", "SILVER", "etf_option_proxy", True),
    ("CPER", "COPPER", "etf_option_proxy", True),
    ("USO", "WTI", "etf_option_proxy", True),
    ("BNO", "BRENT", "etf_option_proxy", True),
    ("UNG", "NATGAS", "etf_option_proxy", True),
    ("UGA", "RBOB", "etf_option_proxy", True),
    ("DBA", "AGRICULTURE", "etf_option_proxy", True),
    ("CORN", "CORN", "etf_option_proxy", True),
    ("WEAT", "WHEAT", "etf_option_proxy", True),
    ("SOYB", "SOYBEAN", "etf_option_proxy", True),
    ("CANE", "SUGAR", "etf_option_proxy", True),
    ("JO", "COFFEE", "etf_option_proxy", True),
    ("NIB", "COCOA", "etf_option_proxy", True),
    ("PALL", "PALLADIUM", "etf_option_proxy", True),
    ("PPLT", "PLATINUM", "etf_option_proxy", True),
    ("COW", "LIVESTOCK", "etf_option_proxy", True),
]


@dataclass
class Instrument:
    symbol: str
    product: str
    instrument_type: str
    is_proxy: bool


def import_yfinance(cache_dir: Path | None = None):
    try:
        import yfinance as yf  # type: ignore
    except Exception as exc:
        raise SystemExit(
            "Missing dependency: yfinance. Install it in the Python environment "
            "or connect a yfinance MCP/tool before running this script."
        ) from exc
    if cache_dir is not None and hasattr(yf, "set_tz_cache_location"):
        cache_dir.mkdir(parents=True, exist_ok=True)
        yf.set_tz_cache_location(str(cache_dir))
    return yf


def now_shanghai_iso() -> str:
    if ZoneInfo is None:
        return datetime.now(timezone.utc).isoformat()
    return datetime.now(ZoneInfo("Asia/Shanghai")).isoformat()


def clean_number(value: Any) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except Exception:
        return None
    if math.isnan(number) or math.isinf(number):
        return None
    return number


def stable_hash(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, default=str, ensure_ascii=True).encode("utf-8")
    return hashlib.md5(raw).hexdigest()


def write_raw(raw_dir: Path, source: str, dataset: str, date: str, payload: Any) -> str:
    target_dir = raw_dir / source / dataset / date
    target_dir.mkdir(parents=True, exist_ok=True)
    name = stable_hash(payload) + ".json"
    target = target_dir / name
    target.write_text(json.dumps(payload, ensure_ascii=True, indent=2, default=str), encoding="utf-8")
    return str(target)


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        create table if not exists instrument_master (
          symbol text primary key,
          product text not null,
          instrument_type text not null,
          is_proxy integer not null,
          source text not null,
          updated_at text not null
        );
        create table if not exists futures_daily (
          symbol text not null,
          trade_date text not null,
          open real,
          high real,
          low real,
          close real,
          adj_close real,
          volume real,
          retrieval_time text not null,
          raw_path text,
          primary key (symbol, trade_date)
        );
        create table if not exists options_daily (
          contract_symbol text not null,
          underlying text not null,
          trade_date text not null,
          expiry text,
          option_type text,
          strike real,
          last_price real,
          bid real,
          ask real,
          volume real,
          open_interest real,
          implied_volatility real,
          in_the_money integer,
          is_proxy integer not null,
          retrieval_time text not null,
          raw_path text,
          primary key (contract_symbol, trade_date)
        );
        create table if not exists news_raw (
          news_id text primary key,
          symbol text,
          published_at text,
          source text,
          title text,
          summary text,
          url text,
          content_hash text,
          retrieval_time text not null,
          raw_path text
        );
        create table if not exists news_instrument_map (
          news_id text not null,
          symbol text not null,
          product text,
          relevance real,
          source_rule text,
          created_at text not null,
          primary key (news_id, symbol)
        );
        create table if not exists universe_snapshot (
          trade_date text not null,
          symbol text not null,
          product text not null,
          rank integer not null,
          liquidity_score real,
          is_proxy integer not null,
          selection_reason text,
          retrieval_time text not null,
          primary key (trade_date, symbol)
        );
        create table if not exists active_option_snapshot (
          trade_date text not null,
          contract_symbol text not null,
          underlying text not null,
          rank integer not null,
          activity_score real,
          is_proxy integer not null,
          retrieval_time text not null,
          primary key (trade_date, contract_symbol)
        );
        create table if not exists sentiment_result (
          batch_id text,
          provider text not null default 'agent',
          news_id text,
          product_code text,
          sentiment real,
          relevance real,
          confidence real,
          event_type text,
          impact_horizon text,
          novelty real,
          source_reliability real,
          rationale text,
          model_identity text,
          data_cutoff text,
          created_at text not null,
          primary key (news_id, product_code, provider, model_identity, data_cutoff)
        );
        create table if not exists price_forecast (
          trade_date text not null,
          symbol text not null,
          model_identity text not null,
          probability_up real,
          expected_return real,
          expected_range_low real,
          expected_range_high real,
          volatility real,
          confidence real,
          explanation text,
          data_cutoff text not null,
          primary key (trade_date, symbol, model_identity, data_cutoff)
        );
        create table if not exists run_log (
          run_id text primary key,
          trade_date text not null,
          started_at text not null,
          finished_at text,
          status text not null,
          message text
        );
        """
    )
    conn.commit()


def upsert_instruments(conn: sqlite3.Connection, instruments: Iterable[Instrument], ts: str) -> None:
    conn.executemany(
        """
        insert into instrument_master(symbol, product, instrument_type, is_proxy, source, updated_at)
        values (?, ?, ?, ?, 'yfinance', ?)
        on conflict(symbol) do update set
          product=excluded.product,
          instrument_type=excluded.instrument_type,
          is_proxy=excluded.is_proxy,
          updated_at=excluded.updated_at
        """,
        [(i.symbol, i.product, i.instrument_type, int(i.is_proxy), ts) for i in instruments],
    )
    conn.commit()


def row_to_payload(index_value: Any, row: Any) -> dict[str, Any]:
    return {
        "date": str(index_value.date() if hasattr(index_value, "date") else index_value),
        "open": clean_number(row.get("Open")),
        "high": clean_number(row.get("High")),
        "low": clean_number(row.get("Low")),
        "close": clean_number(row.get("Close")),
        "adj_close": clean_number(row.get("Adj Close")),
        "volume": clean_number(row.get("Volume")),
    }


def fetch_history(yf: Any, instruments: list[Instrument], period: str, date: str, raw_dir: Path, conn: sqlite3.Connection, ts: str) -> list[dict[str, Any]]:
    snapshots: list[dict[str, Any]] = []
    for inst in instruments:
        try:
            hist = yf.Ticker(inst.symbol).history(period=period, auto_adjust=False)
        except Exception as exc:
            print(f"history failed {inst.symbol}: {exc}", file=sys.stderr)
            continue
        if hist is None or hist.empty:
            continue
        rows = []
        for idx, row in hist.iterrows():
            payload = row_to_payload(idx, row)
            rows.append(payload)
            raw_path = write_raw(raw_dir, "yfinance", "daily", date, {"symbol": inst.symbol, **payload})
            conn.execute(
                """
                insert into futures_daily(symbol, trade_date, open, high, low, close, adj_close, volume, retrieval_time, raw_path)
                values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                on conflict(symbol, trade_date) do update set
                  open=excluded.open, high=excluded.high, low=excluded.low, close=excluded.close,
                  adj_close=excluded.adj_close, volume=excluded.volume, retrieval_time=excluded.retrieval_time,
                  raw_path=excluded.raw_path
                """,
                (
                    inst.symbol,
                    payload["date"],
                    payload["open"],
                    payload["high"],
                    payload["low"],
                    payload["close"],
                    payload["adj_close"],
                    payload["volume"],
                    ts,
                    raw_path,
                ),
            )
        if rows:
            latest = rows[-1]
            score = (latest.get("volume") or 0.0) * (latest.get("close") or 1.0)
            snapshots.append({"instrument": inst, "latest": latest, "score": score, "rows": rows})
    conn.commit()
    snapshots.sort(key=lambda item: item["score"], reverse=True)
    return snapshots


def store_universe(conn: sqlite3.Connection, snapshots: list[dict[str, Any]], date: str, max_futures: int, ts: str) -> list[dict[str, Any]]:
    selected = snapshots[:max_futures]
    for rank, item in enumerate(selected, 1):
        inst = item["instrument"]
        conn.execute(
            """
            insert into universe_snapshot(trade_date, symbol, product, rank, liquidity_score, is_proxy, selection_reason, retrieval_time)
            values (?, ?, ?, ?, ?, ?, ?, ?)
            on conflict(trade_date, symbol) do update set
              product=excluded.product, rank=excluded.rank, liquidity_score=excluded.liquidity_score,
              is_proxy=excluded.is_proxy, selection_reason=excluded.selection_reason, retrieval_time=excluded.retrieval_time
            """,
            (
                date,
                inst.symbol,
                inst.product,
                rank,
                clean_number(item["score"]),
                int(inst.is_proxy),
                "recent yfinance history with liquidity proxy",
                ts,
            ),
        )
    conn.commit()
    return selected


def option_payloads(chain: Any, option_type: str) -> list[dict[str, Any]]:
    frame = chain.calls if option_type == "call" else chain.puts
    if frame is None or frame.empty:
        return []
    payloads = []
    for _, row in frame.iterrows():
        payloads.append(
            {
                "contract_symbol": row.get("contractSymbol"),
                "option_type": option_type,
                "strike": clean_number(row.get("strike")),
                "last_price": clean_number(row.get("lastPrice")),
                "bid": clean_number(row.get("bid")),
                "ask": clean_number(row.get("ask")),
                "volume": clean_number(row.get("volume")),
                "open_interest": clean_number(row.get("openInterest")),
                "implied_volatility": clean_number(row.get("impliedVolatility")),
                "in_the_money": row.get("inTheMoney"),
            }
        )
    return payloads


def fetch_options(yf: Any, instruments: list[Instrument], date: str, raw_dir: Path, conn: sqlite3.Connection, ts: str, expiries: int) -> int:
    active: list[tuple[float, dict[str, Any], Instrument, str]] = []
    for inst in instruments:
        try:
            ticker = yf.Ticker(inst.symbol)
            expirations = list(getattr(ticker, "options", []) or [])[:expiries]
        except Exception as exc:
            print(f"options list failed {inst.symbol}: {exc}", file=sys.stderr)
            continue
        for expiry in expirations:
            try:
                chain = ticker.option_chain(expiry)
            except Exception as exc:
                print(f"option chain failed {inst.symbol} {expiry}: {exc}", file=sys.stderr)
                continue
            payloads = option_payloads(chain, "call") + option_payloads(chain, "put")
            raw_path = write_raw(raw_dir, "yfinance", f"options_{inst.symbol.replace('=', '')}", date, {"symbol": inst.symbol, "expiry": expiry, "rows": payloads})
            for payload in payloads:
                contract = payload.get("contract_symbol")
                if not contract:
                    continue
                activity = (payload.get("volume") or 0.0) + (payload.get("open_interest") or 0.0)
                active.append((activity, payload, inst, expiry))
                conn.execute(
                    """
                    insert into options_daily(contract_symbol, underlying, trade_date, expiry, option_type, strike, last_price, bid, ask, volume, open_interest, implied_volatility, in_the_money, is_proxy, retrieval_time, raw_path)
                    values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    on conflict(contract_symbol, trade_date) do update set
                      underlying=excluded.underlying, expiry=excluded.expiry, option_type=excluded.option_type,
                      strike=excluded.strike, last_price=excluded.last_price, bid=excluded.bid, ask=excluded.ask,
                      volume=excluded.volume, open_interest=excluded.open_interest, implied_volatility=excluded.implied_volatility,
                      in_the_money=excluded.in_the_money, is_proxy=excluded.is_proxy, retrieval_time=excluded.retrieval_time,
                      raw_path=excluded.raw_path
                    """,
                    (
                        contract,
                        inst.symbol,
                        date,
                        expiry,
                        payload.get("option_type"),
                        payload.get("strike"),
                        payload.get("last_price"),
                        payload.get("bid"),
                        payload.get("ask"),
                        payload.get("volume"),
                        payload.get("open_interest"),
                        payload.get("implied_volatility"),
                        int(bool(payload.get("in_the_money"))),
                        int(inst.is_proxy),
                        ts,
                        raw_path,
                    ),
                )
    active.sort(key=lambda item: item[0], reverse=True)
    for rank, (activity, payload, inst, _) in enumerate(active[:2000], 1):
        conn.execute(
            """
            insert into active_option_snapshot(trade_date, contract_symbol, underlying, rank, activity_score, is_proxy, retrieval_time)
            values (?, ?, ?, ?, ?, ?, ?)
            on conflict(trade_date, contract_symbol) do update set
              underlying=excluded.underlying, rank=excluded.rank, activity_score=excluded.activity_score,
              is_proxy=excluded.is_proxy, retrieval_time=excluded.retrieval_time
            """,
            (date, payload.get("contract_symbol"), inst.symbol, rank, clean_number(activity), int(inst.is_proxy), ts),
        )
    conn.commit()
    return len(active)


def news_timestamp(item: dict[str, Any]) -> str | None:
    content = item.get("content") if isinstance(item.get("content"), dict) else {}
    value = (
        item.get("providerPublishTime")
        or item.get("pubDate")
        or item.get("publishTime")
        or content.get("pubDate")
        or content.get("displayTime")
    )
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, timezone.utc).isoformat()
    return str(value)


def nested_url(value: Any) -> str:
    if isinstance(value, dict):
        return str(value.get("url") or "")
    if value is None:
        return ""
    return str(value)


def normalize_news_item(item: dict[str, Any]) -> dict[str, Any]:
    content = item.get("content") if isinstance(item.get("content"), dict) else {}
    provider = content.get("provider") if isinstance(content.get("provider"), dict) else {}
    url = (
        item.get("link")
        or item.get("url")
        or nested_url(content.get("canonicalUrl"))
        or nested_url(content.get("clickThroughUrl"))
    )
    title = item.get("title") or content.get("title") or ""
    summary = item.get("summary") or content.get("summary") or content.get("description")
    source = item.get("publisher") or item.get("source") or provider.get("displayName")
    news_id = item.get("uuid") or item.get("id") or content.get("id")
    return {
        "news_id": str(news_id or stable_hash({"title": title, "url": url})),
        "title": str(title),
        "summary": summary,
        "url": str(url or ""),
        "source": source,
        "published_at": news_timestamp(item),
    }


def fetch_news(yf: Any, instruments: list[Instrument], date: str, raw_dir: Path, conn: sqlite3.Connection, ts: str) -> int:
    count = 0
    seen: set[str] = set()
    for inst in instruments:
        try:
            news = yf.Ticker(inst.symbol).news or []
        except Exception as exc:
            print(f"news failed {inst.symbol}: {exc}", file=sys.stderr)
            continue
        raw_path = write_raw(raw_dir, "yfinance", "news", date, {"symbol": inst.symbol, "news": news})
        for item in news:
            normalized = normalize_news_item(item)
            content_hash = stable_hash(
                {
                    "news_id": normalized["news_id"],
                    "title": normalized["title"],
                    "url": normalized["url"],
                }
            )
            conn.execute(
                """
                insert into news_raw(news_id, symbol, published_at, source, title, summary, url, content_hash, retrieval_time, raw_path)
                values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                on conflict(news_id) do update set
                  symbol=excluded.symbol, published_at=excluded.published_at, source=excluded.source,
                  title=excluded.title, summary=excluded.summary, url=excluded.url,
                  content_hash=excluded.content_hash, retrieval_time=excluded.retrieval_time, raw_path=excluded.raw_path
                """,
                (
                    normalized["news_id"],
                    inst.symbol,
                    normalized["published_at"],
                    normalized["source"],
                    normalized["title"],
                    normalized["summary"],
                    normalized["url"],
                    content_hash,
                    ts,
                    raw_path,
                ),
            )
            conn.execute(
                """
                insert into news_instrument_map(news_id, symbol, product, relevance, source_rule, created_at)
                values (?, ?, ?, null, 'yfinance_symbol_news', ?)
                on conflict(news_id, symbol) do update set
                  product=excluded.product, source_rule=excluded.source_rule, created_at=excluded.created_at
                """,
                (normalized["news_id"], inst.symbol, inst.product, ts),
            )
            if content_hash not in seen:
                seen.add(content_hash)
                count += 1
    conn.commit()
    return count


def baseline_forecast(conn: sqlite3.Connection, selected: list[dict[str, Any]], date: str, ts: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in selected:
        inst = item["instrument"]
        hist = item["rows"][-22:]
        closes = [r["close"] for r in hist if r.get("close") is not None]
        if len(closes) < 2:
            continue
        latest = closes[-1]
        prev = closes[-2]
        ret = (latest / prev - 1.0) if prev else 0.0
        returns = []
        for before, after in zip(closes, closes[1:]):
            if before:
                returns.append(after / before - 1.0)
        vol = (sum((r - (sum(returns) / len(returns))) ** 2 for r in returns) / max(len(returns), 1)) ** 0.5 if returns else 0.0
        probability_up = max(0.05, min(0.95, 0.5 + ret * 5.0))
        confidence = max(0.25, min(0.92, 0.55 + min(len(closes), 21) / 60.0 - min(vol, 0.08)))
        forecast = {
            "symbol": inst.symbol,
            "product": inst.product,
            "probability_up": probability_up,
            "expected_return": ret,
            "expected_range_low": ret - 1.5 * vol,
            "expected_range_high": ret + 1.5 * vol,
            "volatility": vol,
            "confidence": confidence,
            "explanation": "Baseline uses latest daily return and 1-month realized volatility; host-model sentiment should refine it.",
        }
        rows.append(forecast)
        conn.execute(
            """
            insert into price_forecast(trade_date, symbol, model_identity, probability_up, expected_return, expected_range_low, expected_range_high, volatility, confidence, explanation, data_cutoff)
            values (?, ?, 'baseline-yfinance-local-v1', ?, ?, ?, ?, ?, ?, ?, ?)
            on conflict(trade_date, symbol, model_identity, data_cutoff) do update set
              probability_up=excluded.probability_up, expected_return=excluded.expected_return,
              expected_range_low=excluded.expected_range_low, expected_range_high=excluded.expected_range_high,
              volatility=excluded.volatility, confidence=excluded.confidence, explanation=excluded.explanation
            """,
            (
                date,
                inst.symbol,
                forecast["probability_up"],
                forecast["expected_return"],
                forecast["expected_range_low"],
                forecast["expected_range_high"],
                forecast["volatility"],
                forecast["confidence"],
                forecast["explanation"],
                ts,
            ),
        )
    conn.commit()
    rows.sort(key=lambda row: row["expected_return"], reverse=True)
    return rows


def write_brief(path: Path, date: str, selected_count: int, option_count: int, news_count: int, forecasts: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    def line(row: dict[str, Any]) -> str:
        return (
            f"{row['symbol']} ({row['product']}): "
            f"return={row['expected_return']:+.2%}, "
            f"up={row['probability_up']:.1%}, "
            f"vol={row['volatility']:.2%}, "
            f"confidence={row['confidence']:.1%}"
        )

    bearish = sorted(forecasts, key=lambda row: row["expected_return"])
    volatile = sorted(forecasts, key=lambda row: row["volatility"], reverse=True)
    output = [
        f"Commodity Derivatives Daily Brief - {date}",
        f"Universe: {selected_count} symbols; active options: {option_count}; news rows: {news_count}; model: baseline-yfinance-local-v1",
        "",
        "Top bullish:",
        *[line(row) for row in forecasts[:10]],
        "",
        "Top bearish:",
        *[line(row) for row in bearish[:10]],
        "",
        "Highest forecast volatility:",
        *[line(row) for row in volatile[:10]],
        "",
        "Note: baseline forecasts are research inputs. Use host-model sentiment from news_raw to refine price_forecast.",
    ]
    path.write_text("\n".join(output) + "\n", encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run yfinance commodity derivatives daily ingestion.")
    parser.add_argument("--date", default=datetime.now().strftime("%Y%m%d"), help="Run date as YYYYMMDD.")
    parser.add_argument("--db", default="work/yfinance-live.db", help="SQLite database path.")
    parser.add_argument("--raw-dir", default="work/yfinance-raw", help="Raw JSON output directory.")
    parser.add_argument("--out", default=None, help="Daily brief output path.")
    parser.add_argument("--max-futures", type=int, default=100, help="Maximum selected yfinance symbols.")
    parser.add_argument("--period", default="90d", help="History period for yfinance.")
    parser.add_argument("--option-expiries", type=int, default=1, help="Number of expiries per optionable symbol.")
    parser.add_argument("--symbols", default="", help="Optional comma-separated symbol override.")
    parser.add_argument("--cache-dir", default="work/yfinance-cache", help="Writable yfinance cache directory.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    yf = import_yfinance(Path(args.cache_dir))
    ts = now_shanghai_iso()
    run_id = stable_hash({"date": args.date, "started_at": ts})[:16]
    db_path = Path(args.db)
    raw_dir = Path(args.raw_dir)
    out_path = Path(args.out or f"outputs/yfinance-brief-{args.date}.txt")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    raw_dir.mkdir(parents=True, exist_ok=True)

    base = [Instrument(*item) for item in FUTURES + PROXIES]
    if args.symbols.strip():
        wanted = {symbol.strip().upper() for symbol in args.symbols.split(",") if symbol.strip()}
        base = [inst for inst in base if inst.symbol.upper() in wanted]

    with sqlite3.connect(db_path) as conn:
        init_db(conn)
        conn.execute(
            "insert into run_log(run_id, trade_date, started_at, status, message) values (?, ?, ?, 'running', '')",
            (run_id, args.date, ts),
        )
        conn.commit()
        try:
            upsert_instruments(conn, base, ts)
            snapshots = fetch_history(yf, base, args.period, args.date, raw_dir, conn, ts)
            selected = store_universe(conn, snapshots, args.date, args.max_futures, ts)
            selected_instruments = [item["instrument"] for item in selected]
            option_count = fetch_options(yf, selected_instruments, args.date, raw_dir, conn, ts, args.option_expiries)
            news_count = fetch_news(yf, selected_instruments, args.date, raw_dir, conn, ts)
            forecasts = baseline_forecast(conn, selected, args.date, ts)
            write_brief(out_path, args.date, len(selected), option_count, news_count, forecasts)
            conn.execute(
                "update run_log set finished_at=?, status='ok', message=? where run_id=?",
                (now_shanghai_iso(), f"brief={out_path}", run_id),
            )
            conn.commit()
        except Exception as exc:
            conn.execute(
                "update run_log set finished_at=?, status='error', message=? where run_id=?",
                (now_shanghai_iso(), str(exc), run_id),
            )
            conn.commit()
            raise

    print(f"db={db_path}")
    print(f"raw_dir={raw_dir}")
    print(f"brief={out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
