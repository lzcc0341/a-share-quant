"""Sina Finance data source — works reliably from this server."""

import os, json, re, time, math
from typing import List, Dict, Optional
from urllib.request import Request, urlopen
from urllib.error import URLError
import urllib.parse

# Remove proxy env vars on import
for _k in ['HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy']:
    os.environ.pop(_k, None)

_HDR = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
    'Referer': 'https://finance.sina.com.cn',
}


# ─── Stock code list ───────────────────────────────────────────────

_STOCK_LIST_CACHE: Dict = {"data": None, "ts": 0}
_CACHE_TTL = 600  # 10 min


def _sina_code(code: str) -> str:
    """Convert pure code to sina-style prefix (sh/sz)."""
    code = str(code).strip()
    if code.startswith(('sh', 'sz')):
        return code
    if code.startswith(('60', '68', '11')):
        return f'sh{code}'
    return f'sz{code}'


def _pure_code(sina_code: str) -> str:
    return sina_code[2:]


def classify_board(code: str) -> str:
    code = str(code)
    if code.startswith("60"):
        return "sh_main"
    elif code.startswith("00"):
        return "sz_main"
    elif code.startswith("30"):
        return "chinext"
    elif code.startswith("68"):
        return "star"
    return "other"


def get_all_stock_codes() -> List[str]:
    """Get all A-share stock codes from Sina's stock list API.
    Returns list of codes like ['sh600000', 'sz000001', ...].
    """
    now = time.time()
    if _STOCK_LIST_CACHE["data"] and now - _STOCK_LIST_CACHE["ts"] < _CACHE_TTL:
        return _STOCK_LIST_CACHE["data"]

    all_codes = []

    # Sina provides a page-based stock list
    # Format: http://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.getHQNodeData
    for market, node in [("sh_a", "sh_a"), ("sz_a", "sz_a")]:
        page = 1
        while True:
            url = (
                f"https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/"
                f"Market_Center.getHQNodeData?"
                f"page={page}&num=80&sort=symbol&asc=1&node={node}&symbol=&_s_r_a=auto"
            )
            try:
                req = Request(url, headers=_HDR)
                resp = urlopen(req, timeout=15)
                text = resp.read().decode('utf-8', errors='replace')
                if not text or text.strip() == 'null':
                    break
                data = json.loads(text)
                if not data:
                    break
                for item in data:
                    all_codes.append(item.get('symbol', ''))
                if len(data) < 80:
                    break
                page += 1
            except Exception:
                break

    if all_codes:
        _STOCK_LIST_CACHE["data"] = all_codes
        _STOCK_LIST_CACHE["ts"] = now

    return all_codes


# ─── Real-time quotes ──────────────────────────────────────────────

_REALTIME_CACHE: Dict = {"data": {}, "ts": 0}
_RT_TTL = 30  # 30 sec


def get_realtime_quotes(codes: List[str]) -> List[Dict]:
    """Fetch real-time quotes from Sina for given codes.
    Returns list of dicts with standardized fields.
    """
    if not codes:
        return []

    results = []
    # Sina supports up to ~800 codes per request; batch by 100
    batch_size = 100
    for i in range(0, len(codes), batch_size):
        batch = codes[i:i + batch_size]
        sina_codes = [_sina_code(c) for c in batch]
        code_str = ','.join(sina_codes)
        url = f'https://hq.sinajs.cn/rn={int(time.time())}&list={code_str}'
        try:
            req = Request(url, headers=_HDR)
            resp = urlopen(req, timeout=15)
            text = resp.read().decode('gbk', errors='replace')
            for line in text.strip().split('\n'):
                if '=' not in line:
                    continue
                m = re.match(r'var hq_str_(\w+)="(.*)";?', line.strip())
                if not m:
                    continue
                scode = m.group(1)
                raw = m.group(2)
                if not raw:
                    continue
                fields = raw.split(',')
                if len(fields) < 32:
                    continue
                pure = _pure_code(scode)
                try:
                    prev_close = float(fields[2]) if fields[2] else 0
                    price = float(fields[3]) if fields[3] else 0
                    change = price - prev_close if prev_close else 0
                    change_pct = (change / prev_close * 100) if prev_close else 0
                    results.append({
                        "code": pure,
                        "name": fields[0],
                        "open": float(fields[1]) if fields[1] else None,
                        "prev_close": prev_close,
                        "price": price,
                        "high": float(fields[4]) if fields[4] else None,
                        "low": float(fields[5]) if fields[5] else None,
                        "volume": int(float(fields[8])) if fields[8] else 0,
                        "amount": float(fields[9]) if fields[9] else 0,
                        "change": round(change, 3),
                        "change_pct": round(change_pct, 2),
                        "date": fields[30] if len(fields) > 30 else "",
                        "time": fields[31] if len(fields) > 31 else "",
                        "board": classify_board(pure),
                    })
                except (ValueError, IndexError):
                    continue
        except Exception:
            continue

    return results


def get_full_market_quotes() -> List[Dict]:
    """Get real-time quotes for the full A-share market via Sina."""
    now = time.time()
    if _REALTIME_CACHE["data"] and now - _REALTIME_CACHE["ts"] < _RT_TTL:
        return list(_REALTIME_CACHE["data"].values())

    codes = get_all_stock_codes()
    if not codes:
        return []

    quotes = get_realtime_quotes(codes)
    cache = {q["code"]: q for q in quotes}
    _REALTIME_CACHE["data"] = cache
    _REALTIME_CACHE["ts"] = now
    return quotes


# ─── K-line (historical) ──────────────────────────────────────────

def get_kline(code: str, scale: int = 240, datalen: int = 300) -> List[Dict]:
    """Fetch K-line data from Sina.
    scale: 5/15/30/60/240 (minutes), 240=daily
    Returns list of {day, open, high, low, close, volume}.
    """
    sina_code = _sina_code(code)
    url = (
        f"https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/"
        f"CN_MarketData.getKLineData?"
        f"symbol={sina_code}&scale={scale}&ma=no&datalen={datalen}"
    )
    try:
        req = Request(url, headers=_HDR)
        resp = urlopen(req, timeout=15)
        text = resp.read().decode('utf-8', errors='replace')
        data = json.loads(text)
        results = []
        for bar in data:
            results.append({
                "date": bar["day"].split(" ")[0] if " " in bar["day"] else bar["day"],
                "open": float(bar["open"]),
                "high": float(bar["high"]),
                "low": float(bar["low"]),
                "close": float(bar["close"]),
                "volume": int(float(bar["volume"])),
            })
        return results
    except Exception as e:
        return []


def get_kline_full(code: str, start_date: str = None, end_date: str = None) -> List[Dict]:
    """Get longer-term daily K-line by fetching up to 1000 bars."""
    bars = get_kline(code, scale=240, datalen=1000)
    if start_date:
        bars = [b for b in bars if b["date"] >= start_date]
    if end_date:
        bars = [b for b in bars if b["date"] <= end_date]
    return bars
