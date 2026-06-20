# -*- coding: utf-8 -*-
"""
Scanner de arbitraje USDT/ARS por consola (modo híbrido depth-aware).

Para la versión visual usá el dashboard web:  python server.py

Muestra:
  1. Dónde COMPRAR USDT más barato PARA TU MONTO (precio promedio real).
  2. Dónde VENDER USDT más caro.
  3. Las mejores RUTAS de arbitraje neto, con comisión de transferencia de red.

Uso:
    python main.py
    python main.py --amount 500000
    python main.py --network BEP20
    python main.py --watch 30
    python main.py --only-spot | --only-p2p
"""

import argparse
import sys
import time
from datetime import datetime

import aggregator
import arbitrage


class C:
    RESET="\033[0m"; BOLD="\033[1m"; DIM="\033[2m"
    GREEN="\033[92m"; RED="\033[91m"; YELLOW="\033[93m"
    CYAN="\033[96m"; MAGENTA="\033[95m"; GREY="\033[90m"


def enable_ansi():
    if sys.platform == "win32":
        try:
            import ctypes
            k = ctypes.windll.kernel32
            k.SetConsoleMode(k.GetStdHandle(-11), 7)
        except Exception:
            pass


def strip_colors():
    for a in dir(C):
        if a.isupper():
            setattr(C, a, "")


def fmt(x):
    return "{:,.2f}".format(x).replace(",", "X").replace(".", ",").replace("X", ".")


def heading(t):
    print("\n%s%s%s" % (C.BOLD + C.CYAN, t, C.RESET))
    print(C.GREY + "─" * 74 + C.RESET)


def src_tag(b):
    if b.source == "directo":
        return C.GREEN + "API" + C.RESET
    if b.source == "fallback":
        return C.YELLOW + "fallback" + C.RESET
    return C.DIM + "CriptoYa" + C.RESET


def run_once(args):
    books, warns = aggregator.gather_books()
    if args.only_spot:
        books = [b for b in books if b.kind == "SPOT"]
    elif args.only_p2p:
        books = [b for b in books if b.kind == "P2P"]

    print("%s%s  USDT/ARS · %d exchanges · híbrido depth-aware%s" % (
        C.BOLD, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), len(books), C.RESET))
    for w in warns:
        print("%s⚠ %s%s" % (C.YELLOW, w, C.RESET))

    buys = arbitrage.rank_buys(books, args.amount)
    heading("🟢 COMPRAR USDT más barato (precio promedio real para %s ARS)" % fmt(args.amount))
    print("%-3s %-14s %-5s %-9s %13s %13s %12s" %
          ("#", "EXCHANGE", "TIPO", "FUENTE", "PRECIO PROM", "MEJOR PUNTA", "VOLUMEN"))
    for i, r in enumerate(buys[:args.top], 1):
        col = C.GREEN if i == 1 else ""
        v = "spot" if not r.book.has_depth else ("%s USDT%s" % (
            fmt(r.liquidity).split(",")[0], "" if r.filled else " ⚠"))
        print("%s%-3d %-14s %-5s %-9s %13s %13s %12s%s" % (
            col, i, r.book.label[:14], r.book.kind, src_tag(r.book),
            fmt(r.avg_price), fmt(r.best_price), v, C.RESET))

    notional = buys[0].fill.usdt if buys else args.amount / 1500.0
    sells = arbitrage.rank_sells(books, notional)
    heading("🔴 VENDER USDT más caro (precio promedio real para %s USDT)" % fmt(notional))
    print("%-3s %-14s %-5s %-9s %13s %13s" %
          ("#", "EXCHANGE", "TIPO", "FUENTE", "PRECIO PROM", "MEJOR PUNTA"))
    for i, r in enumerate(sells[:args.top], 1):
        col = C.RED if i == 1 else ""
        print("%s%-3d %-14s %-5s %-9s %13s %13s%s" % (
            col, i, r.book.label[:14], r.book.kind, src_tag(r.book),
            fmt(r.avg_price), fmt(r.best_price), C.RESET))

    routes = arbitrage.best_routes(books, args.amount, args.network, limit=args.top)
    heading("💱 MEJORES RUTAS DE ARBITRAJE NETO (red %s, presupuesto %s ARS)" %
            (args.network, fmt(args.amount)))
    print("%-3s %-30s %9s %9s %14s" % ("#", "RUTA (comprar → vender)", "BRUTO%", "NETO%", "GANANCIA ARS"))
    for i, r in enumerate(routes, 1):
        col = C.GREEN if r.profit_pct > 0 else (C.YELLOW if r.profit_pct > -0.5 else C.RED)
        extra = ""
        if r.internal:
            extra += C.CYAN + " [interno]" + C.RESET
        if not r.filled:
            extra += C.YELLOW + " [parcial]" + C.RESET
        ruta = "%s→%s" % (r.buy.label, r.sell.label)
        print("%s%-3d%s %-30s %8.2f%% %s%8.2f%%%s %s%14s%s%s" % (
            C.BOLD if i == 1 else "", i, C.RESET, ruta[:30], r.gross_pct,
            col, r.profit_pct, C.RESET, col, fmt(r.profit_ars), C.RESET, extra))

    best = routes[0] if routes else None
    if best and best.profit_pct > 0:
        transfer = ("movés USDT interno (sin fee red)" if best.internal
                    else "transferí %s (fee %.2f USDT)" % (best.network, best.fee_usdt))
        print("\n%s✔ Mejor:%s comprá en %s a %s, %s, vendé en %s a %s → %s+%s ARS (%.2f%%)%s" % (
            C.GREEN + C.BOLD, C.RESET, best.buy.label, fmt(best.buy_price), transfer,
            best.sell.label, fmt(best.sell_price), C.GREEN + C.BOLD,
            fmt(best.profit_ars), best.profit_pct, C.RESET))
    else:
        print("\n%s⚠ No hay arbitraje rentable ahora tras descontar comisiones.%s" %
              (C.YELLOW, C.RESET))


def main():
    p = argparse.ArgumentParser(description="Scanner de arbitraje USDT/ARS (híbrido)")
    p.add_argument("--amount", type=float, default=1_000_000)
    p.add_argument("--network", default="auto",
                   help="Red de transferencia, o 'auto' para la más barata por ruta")
    p.add_argument("--top", type=int, default=10)
    p.add_argument("--watch", type=int, default=0)
    p.add_argument("--only-spot", action="store_true")
    p.add_argument("--only-p2p", action="store_true")
    p.add_argument("--no-color", action="store_true")
    args = p.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    if args.no_color:
        strip_colors()
    else:
        enable_ansi()

    try:
        if args.watch > 0:
            while True:
                print("\033[2J\033[H", end="")
                run_once(args)
                print("\n%sActualizando en %ds... (Ctrl+C para salir)%s" % (C.DIM, args.watch, C.RESET))
                time.sleep(args.watch)
        else:
            run_once(args)
    except KeyboardInterrupt:
        print("\nChau 👋")
    except RuntimeError as e:
        print("%sError:%s %s" % (C.RED, C.RESET, e))
        sys.exit(1)


if __name__ == "__main__":
    main()
