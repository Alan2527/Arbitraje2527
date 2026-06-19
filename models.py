# -*- coding: utf-8 -*-
"""
Modelo de datos y lógica de profundidad (depth-aware).

NO toca la red. Acá vive:
  - Ad: un anuncio P2P (o una cotización spot representada como un anuncio).
  - ExchangeBook: el "libro" de un exchange (anuncios de compra y de venta).
  - cost_to_buy / revenue_to_sell: caminan los anuncios para calcular el precio
    PROMEDIO REAL necesario para mover TU monto, no el de la primera punta.
"""

# Liquidez ficticia para fuentes spot/sin profundidad (Fiwind, fallback CriptoYa):
# se trata como si hubiera liquidez infinita a ese único precio.
DEEP = 1e12


class Ad:
    """Un anuncio: precio en ARS por 1 USDT, volumen y límites por operación."""

    def __init__(self, price, usdt_available, min_ars=0, max_ars=None, merchant=""):
        self.price = float(price)
        self.usdt_available = float(usdt_available or 0)
        self.min_ars = float(min_ars or 0)
        self.max_ars = float(max_ars) if max_ars else None
        self.merchant = merchant or ""


class Fill:
    """Resultado de caminar el libro: cuánto se movió y a qué precio promedio."""

    def __init__(self, usdt, ars, avg_price, filled, levels, requested):
        self.usdt = usdt            # USDT efectivamente comprados/vendidos
        self.ars = ars              # ARS gastados (compra) o recibidos (venta)
        self.avg_price = avg_price  # precio promedio ponderado real
        self.filled = filled        # ¿se pudo completar todo el monto pedido?
        self.levels = levels        # cuántos anuncios hubo que usar
        self.requested = requested  # monto pedido (ARS en compra, USDT en venta)


def cost_to_buy(ads, ars_budget):
    """
    Camina los anuncios de COMPRA (donde YO compro USDT) de más barato a más
    caro, gastando hasta ars_budget. Devuelve el precio promedio real.
    """
    ads = sorted(ads, key=lambda a: a.price)
    remaining = ars_budget
    usdt = 0.0
    spent = 0.0
    levels = 0
    for ad in ads:
        if remaining <= 0:
            break
        cap_ars = ad.usdt_available * ad.price
        if ad.max_ars:
            cap_ars = min(cap_ars, ad.max_ars)
        take = min(remaining, cap_ars)
        if take <= 0:
            continue
        usdt += take / ad.price
        spent += take
        remaining -= take
        levels += 1
    filled = remaining <= max(1e-6, ars_budget * 1e-9)
    avg = (spent / usdt) if usdt > 0 else 0.0
    return Fill(usdt, spent, avg, filled, levels, ars_budget)


def revenue_to_sell(ads, usdt_amount):
    """
    Camina los anuncios de VENTA (donde YO vendo USDT) de más caro a más barato,
    vendiendo hasta usdt_amount. Devuelve el precio promedio real recibido.
    """
    ads = sorted(ads, key=lambda a: a.price, reverse=True)
    remaining = usdt_amount
    ars = 0.0
    sold = 0.0
    levels = 0
    for ad in ads:
        if remaining <= 0:
            break
        cap_usdt = ad.usdt_available
        if ad.max_ars:
            cap_usdt = min(cap_usdt, ad.max_ars / ad.price)
        take = min(remaining, cap_usdt)
        if take <= 0:
            continue
        ars += take * ad.price
        sold += take
        remaining -= take
        levels += 1
    filled = remaining <= max(1e-6, usdt_amount * 1e-9)
    avg = (ars / sold) if sold > 0 else 0.0
    return Fill(sold, ars, avg, filled, levels, usdt_amount)


class ExchangeBook:
    """El libro de un exchange: anuncios de compra y de venta ya normalizados."""

    def __init__(self, name, label, kind, base, source, buy_ads, sell_ads, error=None):
        self.name = name        # id corto: "binance"
        self.label = label      # display: "Binance P2P"
        self.kind = kind        # "P2P" / "SPOT"
        self.base = base        # exchange base para agrupar fee de retiro
        self.source = source    # "directo" / "criptoya" / "fallback"
        self.buy_ads = buy_ads or []    # donde YO compro USDT
        self.sell_ads = sell_ads or []  # donde YO vendo USDT
        self.error = error      # mensaje si algo falló

    @property
    def has_depth(self):
        return self.source == "directo"

    @property
    def best_buy_price(self):
        return min((a.price for a in self.buy_ads), default=0.0)

    @property
    def best_sell_price(self):
        return max((a.price for a in self.sell_ads), default=0.0)

    @property
    def buy_liquidity(self):
        return sum(a.usdt_available for a in self.buy_ads)

    @property
    def sell_liquidity(self):
        return sum(a.usdt_available for a in self.sell_ads)

    @property
    def can_buy(self):
        return bool(self.buy_ads)

    @property
    def can_sell(self):
        return bool(self.sell_ads)
