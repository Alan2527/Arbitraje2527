# -*- coding: utf-8 -*-
"""
Runner de alertas (pensado para correr en GitHub Actions, sin la PC abierta).

Evalúa DOS tipos de oportunidad y manda un push (ntfy) por cada una:

  TAKER  : tomás ofertas existentes (depth-aware). Ejecución inmediata/segura.
           Umbral: MIN_NET_PCT.
  MAKER  : posteás tu propia orden/anuncio (mejor precio, pero riesgo de no
           llenarse). Toma la mejor de las variantes maker (compra / venta /
           ambas). Umbral: MIN_MAKER_PCT. Se puede apagar con MAKER_ALERTS=off.

Anti-spam: estado + cooldown independientes para taker y maker (state.json, que
Actions persiste por cache entre corridas).

Variables de entorno:
    NTFY_TOPIC    (requerido)  topic de ntfy
    MIN_NET_PCT   (def 0.5)    umbral de la alerta TAKER  (% neto)
    MIN_MAKER_PCT (def 0.8)    umbral de la alerta MAKER  (% neto)
    MAKER_ALERTS  (def 1)      "0"/"off" desactiva las alertas maker
    AMOUNT_ARS    (def 1000000) presupuesto en ARS
    NETWORK       (def TRC20)  red de transferencia
    COOLDOWN_MIN  (def 60)     minutos mínimos entre avisos del mismo tipo
    NTFY_SERVER   (def https://ntfy.sh)
    STATE_FILE    (def state.json)

Probar local (PowerShell), forzando ambos avisos:
    $env:NTFY_TOPIC="mi-topic"; $env:MIN_NET_PCT="-99"; $env:MIN_MAKER_PCT="-99"; python alert_runner.py
"""

import json
import os
import sys
import time

import aggregator
import arbitrage
import maker
import notify


def env(k, default=None):
    v = os.environ.get(k)
    return v if (v is not None and v != "") else default


def fmt(x):
    return "{:,.0f}".format(x).replace(",", ".")


def load_state(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_state(path, st):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(st, f)
    except Exception as e:
        print("aviso: no pude guardar estado: %s" % e)


def substate(st, kind):
    s = st.get(kind) or {}
    return {"open": bool(s.get("open")), "last": int(s.get("last", 0))}


def decide(is_open, sub, now, cooldown):
    """Devuelve (notificar_ahora, nuevo_subestado)."""
    notify_now = is_open and ((not sub["open"]) or (now - sub["last"] >= cooldown))
    new = {"open": is_open, "last": now if notify_now else sub["last"]}
    return notify_now, new


def best_maker_route(routes):
    """De todas las rutas, la mejor por su mejor variante MAKER (mb/ms/mm)."""
    best, best_pct, best_key = None, -1e9, None
    for r in routes:
        cands = {k: r[k] for k in ("mb", "ms", "mm") if r.get(k) is not None}
        if not cands:
            continue
        k = max(cands, key=cands.get)
        if cands[k] > best_pct:
            best, best_pct, best_key = r, cands[k], k
    return best, best_pct, best_key


def _leg_buy(r, key):
    if key in ("mb", "mm"):
        return "Comprar como MAKER en %s, posteando compra a ~$%s" % (r["buy_label"], fmt(r["buy_bid"]))
    return "Comprar como taker en %s al ask $%s" % (r["buy_label"], fmt(r["buy_ask"]))


def _leg_sell(r, key):
    if key in ("ms", "mm"):
        return "Vender como MAKER en %s, posteando venta a ~$%s" % (r["sell_label"], fmt(r["sell_ask"]))
    return "Vender como taker en %s al bid $%s" % (r["sell_label"], fmt(r["sell_bid"]))


VAR_NAME = {"mb": "Maker en compra", "ms": "Maker en venta", "mm": "Maker / Maker"}


def main():
    topic = env("NTFY_TOPIC")
    if not topic:
        print("ERROR: falta NTFY_TOPIC.")
        sys.exit(1)

    taker_thr = float(env("MIN_NET_PCT", "0.5"))
    maker_thr = float(env("MIN_MAKER_PCT", "0.8"))
    maker_on = str(env("MAKER_ALERTS", "1")).lower() not in ("0", "off", "false", "no")
    amount = float(env("AMOUNT_ARS", "1000000"))
    network = env("NETWORK", "TRC20")
    cooldown = int(env("COOLDOWN_MIN", "60")) * 60
    server = env("NTFY_SERVER", "https://ntfy.sh")
    state_path = env("STATE_FILE", "state.json")

    # 1) Escanear una sola vez.
    books, warns = aggregator.gather_books()
    for w in warns:
        print("aviso:", w)

    # 2a) Mejor ruta TAKER (depth-aware).
    troutes = arbitrage.best_routes(books, amount, network, limit=1)
    tbest = troutes[0] if troutes else None
    tnet = tbest.profit_pct if tbest else -999.0

    # 2b) Mejor ruta MAKER (puntas).
    mbest, mnet, mkey = (None, -999.0, None)
    if maker_on:
        mroutes = maker.maker_routes(books, amount, network, limit=30)
        mbest, mnet, mkey = best_maker_route(mroutes)

    now = int(time.time())
    st = load_state(state_path)

    t_open = tbest is not None and tnet >= taker_thr
    m_open = maker_on and mbest is not None and mnet >= maker_thr
    t_notify, st_t = decide(t_open, substate(st, "taker"), now, cooldown)
    m_notify, st_m = decide(m_open, substate(st, "maker"), now, cooldown)
    save_state(state_path, {"taker": st_t, "maker": st_m})

    print("TAKER: %.3f%% (umbral %.2f, abierto=%s, notif=%s)" % (tnet, taker_thr, t_open, t_notify))
    if maker_on:
        kname = VAR_NAME.get(mkey, mkey)
        print("MAKER: %.3f%% [%s] (umbral %.2f, abierto=%s, notif=%s)" % (mnet, kname, maker_thr, m_open, m_notify))
    else:
        print("MAKER: desactivado (MAKER_ALERTS=off)")

    # 3) Enviar pushes.
    if t_notify:
        fee_txt = "interno (sin fee red)" if tbest.internal else "%s (fee %.2f USDT)" % (network, tbest.fee_usdt)
        part = "  [liquidez parcial]" if not tbest.filled else ""
        body = ("+%.2f%% neto  (+$%s ARS sobre $%s)%s\n"
                "Comprar: %s a $%s\nVender:  %s a $%s\nTransferir: %s\n"
                "Ejecucion inmediata (tomas las ofertas).") % (
            tnet, fmt(tbest.profit_ars), fmt(amount), part,
            tbest.buy.label, fmt(tbest.buy_price),
            tbest.sell.label, fmt(tbest.sell_price), fee_txt)
        _send(topic, "Arbitraje TAKER USDT/ARS", body, "rotating_light,moneybag", server)

    if m_notify:
        fee_txt = "interno (sin fee red)" if mbest["internal"] else "%s (fee %.2f USDT)" % (network, mbest["fee_usdt"])
        tt = mbest.get("tt")
        tt_txt = ("%+.2f%%" % tt) if tt is not None else "—"
        body = ("+%.2f%% neto  [%s]\n%s\n%s\nTransferir: %s\n"
                "OJO: precio maker, tu orden puede no llenarse. (Como taker: %s)") % (
            mnet, VAR_NAME.get(mkey, mkey),
            _leg_buy(mbest, mkey), _leg_sell(mbest, mkey), fee_txt, tt_txt)
        _send(topic, "Arbitraje MAKER USDT/ARS", body, "dart,moneybag", server)

    if not (t_notify or m_notify):
        print("nada que notificar (o en cooldown).")


def _send(topic, title, body, tags, server):
    try:
        ok = notify.send(topic, body, title=title, tags=tags, priority="high", server=server)
        print("NOTIFICADO [%s]: %s" % (title, ok))
    except Exception as e:
        print("ERROR enviando '%s': %s" % (title, e))


if __name__ == "__main__":
    main()
