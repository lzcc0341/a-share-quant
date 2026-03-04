"""Backtest engine for classic strategies."""

import numpy as np
import pandas as pd
from indicators import SMA, EMA, MACD, RSI, BBANDS


def _base_metrics(equity_curve: pd.Series, trades: list):
    """Compute standard metrics from an equity curve."""
    total_return = (equity_curve.iloc[-1] / equity_curve.iloc[0]) - 1
    days = len(equity_curve)
    annual_return = (1 + total_return) ** (252 / max(days, 1)) - 1

    # Max drawdown
    rolling_max = equity_curve.cummax()
    drawdown = (equity_curve - rolling_max) / rolling_max
    max_drawdown = drawdown.min()

    # Sharpe
    daily_ret = equity_curve.pct_change().dropna()
    sharpe = (daily_ret.mean() / daily_ret.std() * np.sqrt(252)) if daily_ret.std() > 0 else 0

    # Win rate
    wins = sum(1 for t in trades if t.get("pnl", 0) > 0)
    win_rate = wins / len(trades) if trades else 0

    return {
        "total_return": round(total_return * 100, 2),
        "annual_return": round(annual_return * 100, 2),
        "max_drawdown": round(max_drawdown * 100, 2),
        "sharpe": round(sharpe, 2),
        "win_rate": round(win_rate * 100, 2),
        "num_trades": len(trades),
        "equity_curve": equity_curve.tolist(),
        "dates": equity_curve.index.astype(str).tolist(),
    }


def backtest_dual_ma(df: pd.DataFrame, short_period: int = 5, long_period: int = 20, initial_capital: float = 100000):
    """Double moving average crossover."""
    close = df["close"].astype(float)
    ma_short = SMA(close, short_period)
    ma_long = SMA(close, long_period)

    position = 0
    cash = initial_capital
    shares = 0
    equity = []
    trades = []
    entry_price = 0

    for i in range(len(df)):
        price = close.iloc[i]
        if pd.isna(ma_short.iloc[i]) or pd.isna(ma_long.iloc[i]):
            equity.append(cash)
            continue

        # Golden cross – buy
        if i > 0 and ma_short.iloc[i] > ma_long.iloc[i] and ma_short.iloc[i - 1] <= ma_long.iloc[i - 1] and position == 0:
            shares = int(cash / price / 100) * 100
            if shares > 0:
                cash -= shares * price
                position = 1
                entry_price = price

        # Death cross – sell
        elif i > 0 and ma_short.iloc[i] < ma_long.iloc[i] and ma_short.iloc[i - 1] >= ma_long.iloc[i - 1] and position == 1:
            cash += shares * price
            pnl = (price - entry_price) * shares
            trades.append({"pnl": pnl})
            shares = 0
            position = 0

        equity.append(cash + shares * price)

    equity_series = pd.Series(equity, index=df.index[:len(equity)])
    return _base_metrics(equity_series, trades)


def backtest_macd(df: pd.DataFrame, fast: int = 12, slow: int = 26, signal: int = 9, initial_capital: float = 100000):
    close = df["close"].astype(float)
    macd_line, signal_line, hist = MACD(close, fast, slow, signal)

    position = 0
    cash = initial_capital
    shares = 0
    equity = []
    trades = []
    entry_price = 0

    for i in range(len(df)):
        price = close.iloc[i]
        if pd.isna(macd_line.iloc[i]) or pd.isna(signal_line.iloc[i]):
            equity.append(cash)
            continue

        if i > 0 and macd_line.iloc[i] > signal_line.iloc[i] and macd_line.iloc[i - 1] <= signal_line.iloc[i - 1] and position == 0:
            shares = int(cash / price / 100) * 100
            if shares > 0:
                cash -= shares * price
                position = 1
                entry_price = price

        elif i > 0 and macd_line.iloc[i] < signal_line.iloc[i] and macd_line.iloc[i - 1] >= signal_line.iloc[i - 1] and position == 1:
            cash += shares * price
            trades.append({"pnl": (price - entry_price) * shares})
            shares = 0
            position = 0

        equity.append(cash + shares * price)

    equity_series = pd.Series(equity, index=df.index[:len(equity)])
    return _base_metrics(equity_series, trades)


def backtest_rsi(df: pd.DataFrame, period: int = 14, oversold: int = 30, overbought: int = 70, initial_capital: float = 100000):
    close = df["close"].astype(float)
    rsi = RSI(close, period)

    position = 0
    cash = initial_capital
    shares = 0
    equity = []
    trades = []
    entry_price = 0

    for i in range(len(df)):
        price = close.iloc[i]
        if pd.isna(rsi.iloc[i]):
            equity.append(cash)
            continue

        if rsi.iloc[i] < oversold and position == 0:
            shares = int(cash / price / 100) * 100
            if shares > 0:
                cash -= shares * price
                position = 1
                entry_price = price

        elif rsi.iloc[i] > overbought and position == 1:
            cash += shares * price
            trades.append({"pnl": (price - entry_price) * shares})
            shares = 0
            position = 0

        equity.append(cash + shares * price)

    equity_series = pd.Series(equity, index=df.index[:len(equity)])
    return _base_metrics(equity_series, trades)


def backtest_bbands(df: pd.DataFrame, period: int = 20, std_dev: float = 2.0, initial_capital: float = 100000):
    close = df["close"].astype(float)
    upper, mid, lower = BBANDS(close, period, std_dev)

    position = 0
    cash = initial_capital
    shares = 0
    equity = []
    trades = []
    entry_price = 0

    for i in range(len(df)):
        price = close.iloc[i]
        if pd.isna(lower.iloc[i]):
            equity.append(cash)
            continue

        if price < lower.iloc[i] and position == 0:
            shares = int(cash / price / 100) * 100
            if shares > 0:
                cash -= shares * price
                position = 1
                entry_price = price

        elif price > upper.iloc[i] and position == 1:
            cash += shares * price
            trades.append({"pnl": (price - entry_price) * shares})
            shares = 0
            position = 0

        equity.append(cash + shares * price)

    equity_series = pd.Series(equity, index=df.index[:len(equity)])
    return _base_metrics(equity_series, trades)


STRATEGIES = {
    "dual_ma": backtest_dual_ma,
    "macd": backtest_macd,
    "rsi": backtest_rsi,
    "bbands": backtest_bbands,
}
