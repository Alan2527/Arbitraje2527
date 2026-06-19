# -*- coding: utf-8 -*-
"""
Registrador del histórico del spread.

Toma una foto del mejor arbitraje del momento y la guarda en la base SQLite,
cada cierto intervalo. Dejalo corriendo en una terminal para acumular datos y
después mirar en el dashboard a qué hora del día se abre el spread.

Uso:
    python collector.py                # loop cada 5 min (config.RECORD_INTERVAL)
    python collector.py --interval 60  # cada 60 segundos
    python collector.py --once         # una sola foto y sale

Nota: si dejás el dashboard (server.py) abierto, ya registra solo. Este script
es para cuando NO querés tener el dashboard abierto.
"""

import argparse
import sys
import time
from datetime import datetime

import config
import history
import server  # reutilizamos server.scan()


def snapshot():
    res = server.scan(config.HISTORY_AMOUNT, config.HISTORY_NETWORK, "all", 12)
    best = history.record(res)
    now = datetime.now().strftime("%H:%M:%S")
    if best:
        sign = "+" if best["net_pct"] > 0 else ""
        print("[%s] %s -> %s | neto %s%.2f%% (%s%.0f ARS)%s" % (
            now, best["buy_label"], best["sell_label"], sign, best["net_pct"],
            sign, best["profit_ars"], "" if best["filled"] else " [parcial]"))
    else:
        print("[%s] sin rutas" % now)
    return best


def main():
    p = argparse.ArgumentParser(description="Registrador del histórico de spread")
    p.add_argument("--interval", type=int, default=config.RECORD_INTERVAL,
                   help="Segundos entre fotos (default %d)" % config.RECORD_INTERVAL)
    p.add_argument("--once", action="store_true", help="Una sola foto y salir")
    args = p.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    history.init_db()
    print("Registrando en %s" % config.HISTORY_DB)

    if args.once:
        snapshot()
        return

    print("Cada %d s. Ctrl+C para frenar.\n" % args.interval)
    try:
        while True:
            try:
                snapshot()
            except Exception as e:
                print("  ! error en la foto: %s: %s" % (type(e).__name__, e))
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\nFrenado. Chau 👋")


if __name__ == "__main__":
    main()
