# -*- coding: utf-8 -*-
"""
Cliente del agregador CriptoYa (https://criptoya.com).

Una sola request trae los precios de compra/venta de USDT en TODOS los
exchanges argentinos (spot/locales) y P2P, con comisiones de trading ya
incluidas en los campos totalAsk / totalBid.

API pública, sin API key. Esquema por exchange:
    {
      "ask":      precio para COMPRAR USDT (sin comisión)
      "totalAsk": precio para COMPRAR USDT (CON comisión de trading)  <-- usamos este
      "bid":      precio para VENDER USDT (sin comisión)
      "totalBid": precio para VENDER USDT (CON comisión de trading)   <-- usamos este
      "time":     timestamp unix de la cotización
    }
"""

import json
import urllib.request
import urllib.error

BASE_URL = "https://criptoya.com/api"
TIMEOUT = 20


class Quote:
    """Cotización de un exchange para un par cripto/fiat."""

    def __init__(self, exchange, ask, total_ask, bid, total_bid, ts):
        self.exchange = exchange          # nombre crudo (ej: "binancep2p")
        self.ask = ask
        self.total_ask = total_ask        # lo que PAGÁS por 1 USDT (compra)
        self.bid = bid
        self.total_bid = total_bid        # lo que RECIBÍS por 1 USDT (venta)
        self.ts = ts

    @property
    def is_p2p(self):
        return self.exchange.endswith("p2p")

    @property
    def base_exchange(self):
        """Nombre del exchange sin el sufijo p2p (para agrupar fees de retiro)."""
        return self.exchange[:-3] if self.is_p2p else self.exchange

    @property
    def kind(self):
        return "P2P" if self.is_p2p else "SPOT"

    @property
    def can_buy(self):
        return self.total_ask and self.total_ask > 0

    @property
    def can_sell(self):
        return self.total_bid and self.total_bid > 0


def fetch_quotes(coin, fiat, amount):
    """Trae las cotizaciones de CriptoYa y devuelve una lista de Quote."""
    url = "%s/%s/%s/%s" % (BASE_URL, coin, fiat, amount)
    req = urllib.request.Request(url, headers={"User-Agent": "arbitraje-usdt/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as e:
        raise RuntimeError("No se pudo conectar a CriptoYa: %s" % e)
    except json.JSONDecodeError as e:
        raise RuntimeError("Respuesta inválida de CriptoYa: %s" % e)

    quotes = []
    for name, d in data.items():
        if not isinstance(d, dict):
            continue
        quotes.append(Quote(
            exchange=name,
            ask=d.get("ask", 0) or 0,
            total_ask=d.get("totalAsk", 0) or 0,
            bid=d.get("bid", 0) or 0,
            total_bid=d.get("totalBid", 0) or 0,
            ts=d.get("time", 0) or 0,
        ))
    return quotes
