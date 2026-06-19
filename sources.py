# -*- coding: utf-8 -*-
"""
Clientes de red: traen los anuncios crudos de cada exchange y los normalizan
a objetos Ad. Todo con la librería estándar (urllib).

Directos (con profundidad real): Binance, Bybit, OKX P2P.
Vía CriptoYa (precio único, sin profundidad): BingX, Fiwind y fallback.
"""

import json
import urllib.request
import urllib.error

from models import Ad

TIMEOUT = 20
ROWS = 20  # anuncios a traer por lado (suele alcanzar para varios cientos de USDT)
UA = "Mozilla/5.0 (arbitraje-usdt)"


# --- Helpers HTTP -----------------------------------------------------------
def _get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return json.loads(r.read().decode("utf-8"))


def _post_json(url, body):
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={
        "User-Agent": UA, "Content-Type": "application/json", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return json.loads(r.read().decode("utf-8"))


# --- Binance P2P ------------------------------------------------------------
# tradeType BUY  -> anuncios donde el comerciante VENDE (yo COMPRO USDT)
# tradeType SELL -> anuncios donde el comerciante COMPRA (yo VENDO USDT)
def _binance_side(trade_type):
    body = {"page": 1, "rows": ROWS, "asset": "USDT",
            "tradeType": trade_type, "fiat": "ARS", "payTypes": []}
    d = _post_json("https://p2p.binance.com/bapi/c2c/v2/friendly/c2c/adv/search", body)
    ads = []
    for it in d.get("data", []):
        adv = it.get("adv", {})
        adt = it.get("advertiser", {})
        ads.append(Ad(adv.get("price"), adv.get("surplusAmount"),
                      adv.get("minSingleTransAmount"), adv.get("maxSingleTransAmount"),
                      adt.get("nickName", "")))
    return ads


def binance_p2p():
    return _binance_side("BUY"), _binance_side("SELL")


# --- Bybit P2P --------------------------------------------------------------
# side "1" -> yo COMPRO USDT ; side "0" -> yo VENDO USDT
def _bybit_side(side):
    body = {"tokenId": "USDT", "currencyId": "ARS", "payment": [],
            "side": side, "size": str(ROWS), "page": "1"}
    d = _post_json("https://api2.bybit.com/fiat/otc/item/online", body)
    items = d.get("result", {}).get("items", []) or []
    ads = []
    for it in items:
        ads.append(Ad(it.get("price"), it.get("lastQuantity"),
                      it.get("minAmount"), it.get("maxAmount"), it.get("nickName", "")))
    return ads


def bybit_p2p():
    return _bybit_side("1"), _bybit_side("0")


# --- OKX P2P ----------------------------------------------------------------
# side=sell -> comerciante vende (yo COMPRO) ; side=buy -> yo VENDO
def _okx_side(side):
    url = ("https://www.okx.com/v3/c2c/tradingOrders/books"
           "?t=1&quoteCurrency=ARS&baseCurrency=USDT&side=%s"
           "&paymentMethod=all&userType=all&showTrade=false&showFollow=false"
           "&showAlreadyTraded=false&isAbleFilter=false") % side
    d = _get_json(url)
    arr = (d.get("data", {}) or {}).get(side, []) or []
    ads = []
    for it in arr:
        ads.append(Ad(it.get("price"), it.get("availableAmount"),
                      it.get("quoteMinAmountPerOrder"), it.get("quoteMaxAmountPerOrder"),
                      it.get("nickName", "")))
    return ads


def okx_p2p():
    return _okx_side("sell"), _okx_side("buy")


# --- CriptoYa (BingX, Fiwind, fallback) -------------------------------------
def criptoya_raw(coin="usdt", fiat="ars", amount=1000):
    url = "https://criptoya.com/api/%s/%s/%s" % (coin, fiat, amount)
    return _get_json(url)


def criptoya_ads(raw, key):
    """Devuelve (buy_ads, sell_ads) para un exchange dentro del JSON de CriptoYa.
    Como no hay profundidad, se modela como un único anuncio de liquidez 'infinita'."""
    from models import DEEP
    q = raw.get(key) if raw else None
    if not isinstance(q, dict):
        return [], []
    ask = q.get("totalAsk") or 0
    bid = q.get("totalBid") or 0
    buy = [Ad(ask, DEEP, 0, None, "(precio único)")] if ask and ask > 0 else []
    sell = [Ad(bid, DEEP, 0, None, "(precio único)")] if bid and bid > 0 else []
    return buy, sell


# Registro de clientes directos por nombre (lo usa el aggregator).
DIRECT_CLIENTS = {
    "binance_p2p": binance_p2p,
    "bybit_p2p": bybit_p2p,
    "okx_p2p": okx_p2p,
}
