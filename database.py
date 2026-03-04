"""Database helpers – SQLite via aiosqlite."""

import aiosqlite
import os, json
from typing import Optional

DB_PATH = os.path.join(os.path.dirname(__file__), "quant.db")


async def get_db():
    db = await aiosqlite.connect(DB_PATH)
    db.row_factory = aiosqlite.Row
    return db


async def init_db():
    db = await get_db()
    await db.executescript("""
    CREATE TABLE IF NOT EXISTS watchlist (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT NOT NULL UNIQUE,
        name TEXT,
        added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS kline_cache (
        code TEXT NOT NULL,
        trade_date TEXT NOT NULL,
        open REAL, high REAL, low REAL, close REAL,
        volume REAL, amount REAL,
        PRIMARY KEY (code, trade_date)
    );
    """)
    await db.commit()
    await db.close()


# ---- watchlist helpers ----

async def add_watchlist(code: str, name: str = ""):
    db = await get_db()
    try:
        await db.execute(
            "INSERT OR IGNORE INTO watchlist (code, name) VALUES (?, ?)",
            (code, name),
        )
        await db.commit()
    finally:
        await db.close()


async def remove_watchlist(code: str):
    db = await get_db()
    try:
        await db.execute("DELETE FROM watchlist WHERE code = ?", (code,))
        await db.commit()
    finally:
        await db.close()


async def get_watchlist():
    db = await get_db()
    try:
        cursor = await db.execute("SELECT code, name, added_at FROM watchlist ORDER BY added_at DESC")
        rows = await cursor.fetchall()
        return [{"code": r[0], "name": r[1], "added_at": r[2]} for r in rows]
    finally:
        await db.close()
