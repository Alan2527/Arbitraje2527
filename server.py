# -*- coding: utf-8 -*-
"""
Servidor web del scanner de arbitraje USDT/ARS (modo híbrido depth-aware).

Levanta un dashboard en http://localhost:8000 que muestra en vivo:
  - dónde comprar USDT más barato y venderlo más caro PARA TU MONTO
    (precio promedio real, no la primera punta);
  - las mejores rutas de arbitraje neto, con comisión de transferencia de red.

Fuentes: APIs P2P directas de Binance/Bybit/OKX + CriptoYa para BingX/Fiwind.
No requiere instalar nada: solo librería estándar de Python.

Uso:
    python server.py                 # http://localhost:8000
    python server.py --port 9000
"""

import argparse
import json
import os
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
from datetime import datetime

import config
import aggregator
import arbitrage
import history
import maker

HERE = os.path.dirname(os.path.abspath(__file__))


def _buy_dict(r):
    return {
        "exchange": r.book.name, "label": r.book.label, "kind": r.book.kind,
        "source": r.book.source, "avg_price": round(r.avg_price, 2),
        "best_price": round(r.best_price, 2), "liquidity": round(r.liquidity, 1),
        "filled": r.filled, "has_depth": r.book.has_depth,
    }


def _sell_dict(r):
    return {
        "exchange": r.book.name, "label": r.book.label, "kind": r.book.kind,
        "source": r.book.source, "avg_price": round(r.avg_price, 2),
        "best_price": round(r.best_price, 2), "liquidity": round(r.liquidity, 1),
        "filled": r.filled, "has_depth": r.book.has_depth,
    }


def _route_dict(r):
    return {
        "buy": r.buy.name, "buy_label": r.buy.label, "buy_kind": r.buy.kind,
        "buy_source": r.buy.source, "buy_price": round(r.buy_price, 2),
        "sell": r.sell.name, "sell_label": r.sell.label, "sell_kind": r.sell.kind,
        "sell_source": r.sell.source, "sell_price": round(r.sell_price, 2),
        "gross_pct": round(r.gross_pct, 3), "net_pct": round(r.profit_pct, 3),
        "profit_ars": round(r.profit_ars, 2), "internal": r.internal,
        "fee_usdt": r.fee_usdt, "usdt_bought": round(r.usdt_bought, 2),
        "usdt_after": round(r.usdt_after, 2), "ars_returned": round(r.ars_returned, 2),
        "filled": r.filled, "network": r.network,
    }


def scan(amount, network, scope, top):
    """Corre el scan híbrido y devuelve un dict serializable para el dashboard."""
    books, warnings = aggregator.gather_books()

    if scope == "spot":
        books = [b for b in books if b.kind == "SPOT"]
    elif scope == "p2p":
        books = [b for b in books if b.kind == "P2P"]
    # scope == "all" -> sin filtro

    buys = arbitrage.rank_buys(books, amount)
    usdt_notional = buys[0].fill.usdt if buys else amount / 1500.0
    sells = arbitrage.rank_sells(books, usdt_notional)
    routes = arbitrage.best_routes(books, amount, network, limit=top)

    return {
        "ts": datetime.now().strftime("%H:%M:%S"),
        "date": datetime.now().strftime("%Y-%m-%d"),
        "count": len(books),
        "amount": amount,
        "network": network,
        "scope": scope,
        "usdt_notional": round(usdt_notional, 2),
        "warnings": warnings,
        "buys": [_buy_dict(r) for r in buys[:top]],
        "sells": [_sell_dict(r) for r in sells[:top]],
        "routes": [_route_dict(r) for r in routes],
    }


class Handler(BaseHTTPRequestHandler):

    def log_message(self, *a):
        pass  # silencioso

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)

        if parsed.path == "/api/scan":
            qs = parse_qs(parsed.query)
            try:
                amount = float(qs.get("amount", ["1000000"])[0])
                network = qs.get("network", [config.DEFAULT_NETWORK])[0]
                scope = qs.get("scope", ["all"])[0]
                top = int(qs.get("top", ["12"])[0])
                data = scan(amount, network, scope, top)
                body = json.dumps(data).encode("utf-8")
                self._send(200, body, "application/json; charset=utf-8")
            except Exception as e:
                body = json.dumps({"error": "%s: %s" % (type(e).__name__, e)}).encode("utf-8")
                self._send(500, body, "application/json; charset=utf-8")
            return

        if parsed.path in ("/", "/index.html"):
            path = os.path.join(HERE, "dashboard.html")
            try:
                with open(path, "rb") as f:
                    self._send(200, f.read(), "text/html; charset=utf-8")
            except FileNotFoundError:
                self._send(404, b"dashboard.html no encontrado", "text/plain")
            return

        if parsed.path == "/api/maker":
            qs = parse_qs(parsed.query)
            try:
                amount = float(qs.get("amount", ["1000000"])[0])
                network = qs.get("network", [config.DEFAULT_NETWORK])[0]
                books, warnings = aggregator.gather_books()
                data = maker.analyze(books, amount, network, limit=14)
                data.update({
                    "amount": amount, "network": network, "warnings": warnings,
                    "taker_fee": config.P2P_TAKER_FEE_PCT, "maker_fee": config.P2P_MAKER_FEE_PCT,
                    "ts": datetime.now().strftime("%H:%M:%S"),
                })
                body = json.dumps(data).encode("utf-8")
                self._send(200, body, "application/json; charset=utf-8")
            except Exception as e:
                body = json.dumps({"error": "%s: %s" % (type(e).__name__, e)}).encode("utf-8")
                self._send(500, body, "application/json; charset=utf-8")
            return

        if parsed.path == "/api/networks":
            body = json.dumps(list(config.NETWORK_FEES.keys())).encode("utf-8")
            self._send(200, body, "application/json; charset=utf-8")
            return

        if parsed.path == "/api/history":
            qs = parse_qs(parsed.query)
            try:
                hours = int(qs.get("hours", ["24"])[0])
                data = {
                    "stats": history.stats(),
                    "hourly": history.hourly(),
                    "series": history.recent(hours=hours),
                    "interval": config.RECORD_INTERVAL,
                }
                body = json.dumps(data).encode("utf-8")
                self._send(200, body, "application/json; charset=utf-8")
            except Exception as e:
                body = json.dumps({"error": "%s: %s" % (type(e).__name__, e)}).encode("utf-8")
                self._send(500, body, "application/json; charset=utf-8")
            return

        self._send(404, b"Not found", "text/plain")


def recorder_loop(stop_event):
    """Hilo de fondo: registra una foto del spread cada RECORD_INTERVAL segundos."""
    while not stop_event.is_set():
        try:
            res = scan(config.HISTORY_AMOUNT, config.HISTORY_NETWORK, "all", 12)
            history.record(res)
        except Exception as e:
            print("  ! histórico: error al registrar: %s" % e)
        stop_event.wait(config.RECORD_INTERVAL)


def main():
    p = argparse.ArgumentParser(description="Dashboard web de arbitraje USDT/ARS")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--no-open", action="store_true", help="No abrir el navegador solo")
    p.add_argument("--no-record", action="store_true", help="No registrar histórico")
    args = p.parse_args()

    # Histórico: inicializa la base y arranca el registrador de fondo.
    stop_event = threading.Event()
    if not args.no_record:
        history.init_db()
        t = threading.Thread(target=recorder_loop, args=(stop_event,), daemon=True)
        t.start()

    url = "http://localhost:%d" % args.port
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    print("=" * 60)
    print(" Dashboard de Arbitraje USDT/ARS  (híbrido depth-aware)")
    print(" Abrí en el navegador:  %s" % url)
    print(" Histórico: %s cada %d s" % (
        "OFF" if args.no_record else "ON", config.RECORD_INTERVAL))
    print(" (Ctrl+C para frenar)")
    print("=" * 60)

    if not args.no_open:
        try:
            webbrowser.open(url)
        except Exception:
            pass

    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor frenado. Chau 👋")
        stop_event.set()
        srv.shutdown()


if __name__ == "__main__":
    main()
