# -*- coding: utf-8 -*-
"""
Núcleo de cálculo (depth-aware).

Usa los ExchangeBook que arma el aggregator y calcula:
  - dónde comprar más barato / vender más caro PARA TU MONTO (precio promedio
    real caminando los anuncios, no la primera punta);
  - las mejores rutas de arbitraje neto, descontando la comisión de transferir
    USDT de un exchange a otro (comisión de red).
"""

import config
from models import cost_to_buy, revenue_to_sell


def withdrawal_fee_usdt(base_exchange, network):
    """Comisión de retiro (USDT) del exchange origen para la red dada."""
    if base_exchange in config.WITHDRAWAL_FEE_OVERRIDES:
        return config.WITHDRAWAL_FEE_OVERRIDES[base_exchange]
    return config.NETWORK_FEES.get(network, config.NETWORK_FEES.get("TRC20", 1.0))


class BuyRanking:
    def __init__(self, book, fill):
        self.book = book
        self.fill = fill                 # cost_to_buy(book.buy_ads, budget)
        self.avg_price = fill.avg_price  # precio promedio real para el monto
        self.best_price = book.best_buy_price
        self.liquidity = book.buy_liquidity
        self.filled = fill.filled


class SellRanking:
    def __init__(self, book, fill):
        self.book = book
        self.fill = fill                 # revenue_to_sell(book.sell_ads, usdt)
        self.avg_price = fill.avg_price
        self.best_price = book.best_sell_price
        self.liquidity = book.sell_liquidity
        self.filled = fill.filled


def rank_buys(books, ars_budget):
    """Exchanges ordenados por dónde comprar USDT más barato (precio promedio real)."""
    out = []
    for b in books:
        if not b.can_buy:
            continue
        fill = cost_to_buy(b.buy_ads, ars_budget)
        if fill.usdt <= 0:
            continue
        out.append(BuyRanking(b, fill))
    out.sort(key=lambda r: r.avg_price)
    return out


def rank_sells(books, usdt_amount):
    """Exchanges ordenados por dónde vender USDT más caro (precio promedio real)."""
    out = []
    for b in books:
        if not b.can_sell:
            continue
        fill = revenue_to_sell(b.sell_ads, usdt_amount)
        if fill.usdt <= 0:
            continue
        out.append(SellRanking(b, fill))
    out.sort(key=lambda r: r.avg_price, reverse=True)
    return out


class Route:
    """Comprar en A (con tu presupuesto), transferir, vender en B."""

    def __init__(self, book_a, book_b, ars_budget, network):
        self.buy = book_a
        self.sell = book_b
        self.amount_ars = ars_budget
        self.network = network

        # Compra depth-aware con todo el presupuesto.
        self.buy_fill = cost_to_buy(book_a.buy_ads, ars_budget)
        self.usdt_bought = self.buy_fill.usdt
        self.buy_price = self.buy_fill.avg_price

        # Transferencia: si es la misma base, es interno (sin fee de red).
        self.internal = (book_a.base == book_b.base)
        self.fee_usdt = 0.0 if self.internal else withdrawal_fee_usdt(book_a.base, network)
        self.usdt_after = max(0.0, self.usdt_bought - self.fee_usdt)

        # Venta depth-aware de lo que quedó.
        self.sell_fill = revenue_to_sell(book_b.sell_ads, self.usdt_after)
        self.usdt_sold = self.sell_fill.usdt
        self.sell_price = self.sell_fill.avg_price
        self.ars_returned = self.sell_fill.ars

        self.profit_ars = self.ars_returned - ars_budget
        self.profit_pct = (self.profit_ars / ars_budget * 100) if ars_budget else 0.0

        # ¿Se pudo mover todo el monto en ambos lados?
        self.filled = self.buy_fill.filled and self.sell_fill.filled

    @property
    def gross_pct(self):
        """Spread bruto sin contar la comisión de transferencia."""
        if not self.buy_price:
            return 0.0
        return (self.sell_price - self.buy_price) / self.buy_price * 100


def best_routes(books, ars_budget, network, limit=10):
    """Evalúa todas las combinaciones comprar-A / vender-B con profundidad real."""
    buyers = [b for b in books if b.can_buy]
    sellers = [b for b in books if b.can_sell]

    routes = []
    for a in buyers:
        for b in sellers:
            if a.name == b.name:
                continue
            r = Route(a, b, ars_budget, network)
            if r.usdt_bought <= 0 or r.usdt_sold <= 0:
                continue
            routes.append(r)

    routes.sort(key=lambda r: r.profit_pct, reverse=True)
    return routes[:limit]
