"""A-Share Quantitative Trading App – FastAPI Backend.
Data source: Sina Finance (reliable from this server).
"""

import os, json, traceback
from datetime import datetime
from typing import Optional
from contextlib import asynccontextmanager

import numpy as np
import pandas as pd
from fastapi import FastAPI, Query, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse

from database import init_db, add_watchlist, remove_watchlist, get_watchlist
from indicators import SMA, EMA, MACD, RSI, BBANDS, KDJ
from backtest import STRATEGIES
from sina_api import (
    get_full_market_quotes, get_realtime_quotes, get_kline, get_kline_full,
    classify_board,
)

# Remove proxy at startup
for _k in ['HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy']:
    os.environ.pop(_k, None)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield

app = FastAPI(title="A股量化交易系统", lifespan=lifespan)

STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def _safe(v):
    if v is None:
        return None
    if isinstance(v, float) and (np.isnan(v) or np.isinf(v)):
        return None
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating,)):
        return float(v)
    return v


# ─── Routes ────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def index():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


@app.get("/api/stocks")
async def api_stocks(
    board: Optional[str] = Query(None),
    keyword: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
):
    try:
        quotes = get_full_market_quotes()
    except Exception as e:
        raise HTTPException(500, f"获取行情失败: {e}")

    if board:
        quotes = [q for q in quotes if q.get("board") == board]
    if keyword:
        kw = keyword.lower()
        quotes = [q for q in quotes if kw in q.get("code", "").lower() or kw in q.get("name", "").lower()]

    # Sort by amount descending
    quotes.sort(key=lambda q: q.get("amount", 0) or 0, reverse=True)

    total = len(quotes)
    start = (page - 1) * size
    page_data = quotes[start:start + size]
    return {"data": page_data, "total": total}


@app.get("/api/kline")
async def api_kline(
    code: str = Query(...),
    period: str = Query("daily"),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
):
    scale_map = {"daily": 240, "weekly": 1680, "monthly": 7200, "60min": 60, "30min": 30, "15min": 15, "5min": 5}
    scale = scale_map.get(period, 240)
    datalen = 1000 if scale >= 240 else 500

    try:
        bars = get_kline(code, scale=scale, datalen=datalen)
        if start_date:
            bars = [b for b in bars if b["date"] >= start_date]
        if end_date:
            bars = [b for b in bars if b["date"] <= end_date]
        return {"data": bars}
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(500, str(e))


@app.get("/api/kline_with_indicators")
async def api_kline_indicators(
    code: str = Query(...),
    period: str = Query("daily"),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
):
    scale_map = {"daily": 240, "weekly": 1680, "monthly": 7200}
    scale = scale_map.get(period, 240)

    try:
        bars = get_kline(code, scale=scale, datalen=1000)
        if not bars:
            return {"data": []}

        df = pd.DataFrame(bars)
        close = df["close"].astype(float)
        high = df["high"].astype(float)
        low = df["low"].astype(float)

        for p in [5, 10, 20, 60]:
            df[f"ma{p}"] = SMA(close, p)
        macd_line, signal_line, hist = MACD(close)
        df["macd"] = macd_line
        df["macd_signal"] = signal_line
        df["macd_hist"] = hist
        df["rsi"] = RSI(close)
        upper, mid, lower_bb = BBANDS(close)
        df["bb_upper"] = upper
        df["bb_mid"] = mid
        df["bb_lower"] = lower_bb
        k, d, j = KDJ(high, low, close)
        df["kdj_k"] = k
        df["kdj_d"] = d
        df["kdj_j"] = j

        if start_date:
            df = df[df["date"] >= start_date]
        if end_date:
            df = df[df["date"] <= end_date]

        records = df.replace({np.nan: None}).to_dict(orient="records")
        records = [{k: _safe(v) for k, v in r.items()} for r in records]
        return {"data": records}
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(500, str(e))


@app.get("/api/screener")
async def api_screener(
    board: Optional[str] = None,
    pe_min: Optional[float] = None, pe_max: Optional[float] = None,
    pb_min: Optional[float] = None, pb_max: Optional[float] = None,
    market_cap_min: Optional[float] = None, market_cap_max: Optional[float] = None,
    page: int = 1, size: int = 50,
):
    """Basic screener using real-time data. PE/PB not available from Sina realtime,
    so we filter by change_pct / volume / board only for now."""
    try:
        quotes = get_full_market_quotes()
    except Exception as e:
        raise HTTPException(500, f"获取数据失败: {e}")

    if board:
        quotes = [q for q in quotes if q.get("board") == board]

    # Sort by volume desc
    quotes.sort(key=lambda q: q.get("volume", 0) or 0, reverse=True)
    total = len(quotes)
    start = (page - 1) * size
    return {"data": quotes[start:start + size], "total": total}


@app.post("/api/backtest")
async def api_backtest(
    code: str = Query(...),
    strategy: str = Query("dual_ma"),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    params: Optional[str] = Query(None),
):
    if strategy not in STRATEGIES:
        raise HTTPException(400, f"Unknown strategy: {strategy}")
    try:
        bars = get_kline_full(code, start_date, end_date)
        if not bars:
            raise HTTPException(404, "无K线数据")

        df = pd.DataFrame(bars)
        df.index = pd.RangeIndex(len(df))

        kwargs = {}
        if params:
            kwargs = json.loads(params)
        result = STRATEGIES[strategy](df, **kwargs)
        result["dates"] = df["date"].tolist()[:len(result["equity_curve"])]
        # sanitize
        result["equity_curve"] = [_safe(v) for v in result["equity_curve"]]
        return result
    except HTTPException:
        raise
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(500, str(e))


# ─── Watchlist ─────────────────────────────────────────────────────

@app.get("/api/watchlist")
async def api_get_watchlist():
    items = await get_watchlist()
    if not items:
        return {"data": []}
    codes = [it["code"] for it in items]
    try:
        quotes = get_realtime_quotes(codes)
        qmap = {q["code"]: q for q in quotes}
        for item in items:
            info = qmap.get(item["code"], {})
            item.update(info)
    except Exception:
        pass
    return {"data": items}


@app.post("/api/watchlist/add")
async def api_add_watchlist(code: str = Query(...), name: str = Query("")):
    await add_watchlist(code, name)
    return {"ok": True}


@app.post("/api/watchlist/remove")
async def api_remove_watchlist(code: str = Query(...)):
    await remove_watchlist(code)
    return {"ok": True}


@app.get("/api/realtime")
async def api_realtime(codes: str = Query(...)):
    code_list = [c.strip() for c in codes.split(",") if c.strip()]
    quotes = get_realtime_quotes(code_list)
    return {"data": quotes}


@app.get("/api/top_gainers")
async def api_top_gainers(limit: int = 20):
    quotes = get_full_market_quotes()
    quotes = [q for q in quotes if q.get("price") and q["price"] > 0]
    quotes.sort(key=lambda q: q.get("change_pct", 0), reverse=True)
    return {"data": quotes[:limit]}


@app.get("/api/top_losers")
async def api_top_losers(limit: int = 20):
    quotes = get_full_market_quotes()
    quotes = [q for q in quotes if q.get("price") and q["price"] > 0]
    quotes.sort(key=lambda q: q.get("change_pct", 0))
    return {"data": quotes[:limit]}


@app.get("/api/top_volume")
async def api_top_volume(limit: int = 20):
    quotes = get_full_market_quotes()
    quotes = [q for q in quotes if q.get("volume") and q["volume"] > 0]
    quotes.sort(key=lambda q: q.get("volume", 0), reverse=True)
    return {"data": quotes[:limit]}
