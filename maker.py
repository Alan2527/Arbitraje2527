# -*- coding: utf-8 -*-
"""
Análisis maker/taker sobre las puntas (top of book).

- puntas(): para cada exchange, la mejor punta vendedora (ask, comprás ahí como
  taker) y compradora (bid, vendés ahí como taker), con volumen y spread interno.
- maker_routes(): para cada ruta A->B calcula el neto % en 4 variantes según
  entres como taker o maker en cada pata:
      Taker/Taker  : comprás al ask de A, vendés al bid de B  (pagás el spread)
      Maker compra : comprás al bid de A (posteás anuncio), vendés al bid de B
      Maker venta  : comprás al ask de A, vendés al ask de B (posteás anuncio)
      Maker/Maker  : comprás al bid de A y vendés al ask de B (cobrás el spread)

Maker solo aplica donde podés postear una orden/anuncio: los P2P. En fuentes de
precio único (Fiwind) se marca "maker no aplica".
"""

import config
from arbitrage import resolve_network


def _fees():
    return (config.P2P_TAKER_FEE_PCT / 100.0, config.P2P_MAKER_FEE_PCT / 100.0)


def maker_applies(book):
    # Podés postear tu propio anuncio en P2P. En spot fintech (precio fijo) no.
    return book.kind == "P2P"


def _top_vol(ads, want_max):
    """Volumen (USDT) disponible en el mejor precio de un lado del libro."""
    if not ads:
        return 0.0
    best = max(a.price for a in ads) if want_max else min(a.price for a in ads)
    return sum(a.usdt_available for a in ads if a.price == best)


def puntas(books):
    out = []
    for b in books:
        ask = b.best_buy_price or 0.0    # punta vendedora (lo que pagás como taker al comprar)
        bid = b.best_sell_price or 0.0   # punta compradora (lo que cobrás como taker al vender)
        spread = (ask - bid) if (ask and bid) else 0.0
        spread_pct = (spread / ask * 100.0) if ask else 0.0
        out.append({
            "exchange": b.name, "label": b.label, "kind": b.kind, "source": b.source,
            "ask": round(ask, 2), "bid": round(bid, 2),
            "ask_vol": round(_top_vol(b.buy_ads, want_max=False), 1) if b.has_depth else None,
            "bid_vol": round(_top_vol(b.sell_ads, want_max=True), 1) if b.has_depth else None,
            "spread": round(spread, 2), "spread_pct": round(spread_pct, 3),
            "maker": maker_applies(b), "has_depth": b.has_depth,
        })
    out.sort(key=lambda p: p["ask"] if p["ask"] else 9e18)
    return out


def _net_pct(buy_price, buy_is_maker, sell_price, sell_is_maker, fee_usdt, ars):
    taker_fee, maker_fee = _fees()
    if not buy_price or not sell_price or buy_price <= 0 or sell_price <= 0:
        return None
    buy_eff = buy_price * (1 + (maker_fee if buy_is_maker else taker_fee))
    sell_eff = sell_price * (1 - (maker_fee if sell_is_maker else taker_fee))
    usdt = ars / buy_eff
    usdt_after = usdt - fee_usdt
    if usdt_after <= 0:
        return None
    ars_out = usdt_after * sell_eff
    return (ars_out - ars) / ars * 100.0


def maker_routes(books, ars_budget, network, limit=12):
    routes = []
    for a in books:
        if not a.can_buy:
            continue
        a_maker = maker_applies(a) and a.best_sell_price > 0  # necesita lado bid
        for b in books:
            if not b.can_sell or b.name == a.name:
                continue
            b_maker = maker_applies(b) and b.best_buy_price > 0  # necesita lado ask
            internal = (a.base == b.base)
            if internal:
                used_net, fee = "interno", 0.0
            else:
                used_net, fee = resolve_network(a.base, network)

            a_ask, a_bid = a.best_buy_price, a.best_sell_price
            b_ask, b_bid = b.best_buy_price, b.best_sell_price

            variants = {
                "tt": _net_pct(a_ask, False, b_bid, False, fee, ars_budget),
                "mb": _net_pct(a_bid, True,  b_bid, False, fee, ars_budget) if a_maker else None,
                "ms": _net_pct(a_ask, False, b_ask, True,  fee, ars_budget) if b_maker else None,
                "mm": _net_pct(a_bid, True,  b_ask, True,  fee, ars_budget) if (a_maker and b_maker) else None,
            }
            avail = {k: v for k, v in variants.items() if v is not None}
            if not avail:
                continue
            best_key = max(avail, key=avail.get)
            routes.append({
                "buy": a.name, "buy_label": a.label, "buy_kind": a.kind,
                "sell": b.name, "sell_label": b.label, "sell_kind": b.kind,
                "internal": internal, "fee_usdt": fee, "network": used_net,
                "a_maker": a_maker, "b_maker": b_maker,
                "buy_bid": round(a_bid, 2), "buy_ask": round(a_ask, 2),
                "sell_bid": round(b_bid, 2), "sell_ask": round(b_ask, 2),
                "tt": _r(variants["tt"]), "mb": _r(variants["mb"]),
                "ms": _r(variants["ms"]), "mm": _r(variants["mm"]),
                "best_key": best_key, "best_pct": round(avail[best_key], 3),
            })
    routes.sort(key=lambda r: r["best_pct"], reverse=True)
    return routes[:limit]


def _r(v):
    return round(v, 3) if v is not None else None


def analyze(books, ars_budget, network, limit=12):
    return {
        "puntas": puntas(books),
        "routes": maker_routes(books, ars_budget, network, limit=limit),
    }
