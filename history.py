# -*- coding: utf-8 -*-
"""
Histórico del spread (SQLite, librería estándar).

Guarda una "foto" cada vez que se llama record(): la mejor ruta del momento
(neto %, bruto %, ganancia, de dónde a dónde) más los mejores precios de
compra/venta. Después se consulta:
  - recent()  -> serie temporal para el gráfico de evolución.
  - hourly()  -> promedio/máximo por hora del día => "¿a qué hora se abre?".
  - stats()   -> resumen general.
"""

import sqlite3
import time
from datetime import datetime

import config


def _conn():
    c = sqlite3.connect(config.HISTORY_DB, timeout=15)
    c.execute("PRAGMA journal_mode=WAL")
    return c


def init_db():
    with _conn() as c:
        c.execute("""
            CREATE TABLE IF NOT EXISTS snapshots(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts INTEGER NOT NULL,
                iso TEXT,
                hour INTEGER,
                amount REAL,
                network TEXT,
                best_net_pct REAL,
                best_gross_pct REAL,
                best_profit_ars REAL,
                buy_ex TEXT,
                sell_ex TEXT,
                filled INTEGER,
                best_buy_price REAL,
                best_sell_price REAL
            )""")
        c.execute("CREATE INDEX IF NOT EXISTS idx_ts ON snapshots(ts)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_hour ON snapshots(hour)")


def record(scan_result):
    """Inserta una foto a partir del dict que devuelve server.scan()."""
    d = scan_result
    routes = d.get("routes", []) or []
    best = routes[0] if routes else None
    buys = d.get("buys", []) or []
    sells = d.get("sells", []) or []
    now = datetime.now()
    row = (
        int(now.timestamp()),
        now.strftime("%Y-%m-%d %H:%M:%S"),
        now.hour,
        d.get("amount"),
        d.get("network"),
        best["net_pct"] if best else None,
        best["gross_pct"] if best else None,
        best["profit_ars"] if best else None,
        best["buy_label"] if best else None,
        best["sell_label"] if best else None,
        1 if (best and best.get("filled")) else 0,
        buys[0]["avg_price"] if buys else None,
        sells[0]["avg_price"] if sells else None,
    )
    with _conn() as c:
        c.execute("""INSERT INTO snapshots(ts,iso,hour,amount,network,best_net_pct,
            best_gross_pct,best_profit_ars,buy_ex,sell_ex,filled,best_buy_price,best_sell_price)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""", row)
    return best


def _rows(cur):
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def recent(hours=24, limit=3000):
    """Serie temporal de las últimas `hours` horas."""
    since = int(time.time()) - hours * 3600
    with _conn() as c:
        cur = c.execute("""SELECT ts,iso,best_net_pct,best_gross_pct,best_profit_ars,
            buy_ex,sell_ex,filled FROM snapshots WHERE ts>=? ORDER BY ts ASC LIMIT ?""",
            (since, limit))
        return _rows(cur)


def hourly():
    """Agregado por hora del día (0-23) sobre TODO el histórico."""
    with _conn() as c:
        cur = c.execute("""SELECT hour,
            COUNT(*) n,
            AVG(best_net_pct) avg_net,
            MAX(best_net_pct) max_net,
            MIN(best_net_pct) min_net,
            AVG(CASE WHEN best_net_pct > 0 THEN 1.0 ELSE 0.0 END) frac_pos
            FROM snapshots GROUP BY hour ORDER BY hour""")
        return _rows(cur)


def stats():
    """Resumen general del histórico."""
    with _conn() as c:
        cur = c.execute("""SELECT COUNT(*) n, MIN(ts) first_ts, MAX(ts) last_ts,
            MAX(best_net_pct) best_ever, AVG(best_net_pct) avg_net,
            AVG(CASE WHEN best_net_pct > 0 THEN 1.0 ELSE 0.0 END) frac_pos
            FROM snapshots""")
        rows = _rows(cur)
        return rows[0] if rows else {}
