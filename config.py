# -*- coding: utf-8 -*-
"""
Configuración del scanner de arbitraje USDT.

Acá ajustás las comisiones de retiro (transferencia entre exchanges) y los
parámetros por defecto. Es el ÚNICO archivo que vas a tocar normalmente.
"""

import os

# --- Parámetros por defecto -------------------------------------------------
COIN = "usdt"          # cripto a comparar
FIAT = "ars"           # moneda fiat de referencia
DEFAULT_AMOUNT = 1000  # monto (en cripto) que se le pide a CriptoYa para cotizar

# --- Comisiones de RETIRO / transferencia entre exchanges -------------------
# IMPORTANTE: estos valores son ESTIMADOS y CAMBIAN seguido. Verificalos en la
# pantalla de "Retirar USDT" de cada exchange y actualizalos acá.
#
# El costo de transferir USDT de una exchange a otra es un cargo FIJO en USDT
# que cobra la exchange ORIGEN (de donde retirás) y depende de la RED.
#
# Red más usada y barata en Argentina: TRC20 (Tron) ≈ 1 USDT.

# Costo por defecto (USDT) según la red elegida, si no hay override puntual.
NETWORK_FEES = {
    "TRC20":  1.0,   # Tron — la más común y barata
    "BEP20":  0.5,   # BNB Smart Chain — barata
    "Polygon": 0.5,
    "SOL":    1.0,
    "Arbitrum": 0.5,
    "ERC20":  5.0,   # Ethereum — cara, evitar salvo necesidad
}

# Red por defecto. "auto" = el sistema elige la red MÁS BARATA disponible para
# cada ruta. (También podés fijar una: "TRC20", "BEP20", etc.)
DEFAULT_NETWORK = "auto"

# Override de comisión de retiro por exchange (en USDT). Dos formas:
#   - número  -> esa fee para cualquier red de ese exchange.
#   - dict     -> fee por red; ADEMÁS define qué redes usa ese exchange, así
#                 "auto" elige la más barata SOLO entre esas (las que el exchange
#                 realmente soporta para retirar/depositar).
# Si un exchange no está acá, se usan las redes/fees de NETWORK_FEES.
# Clave = nombre base del exchange (sin el sufijo "p2p"). Verificá los valores
# reales en la pantalla de "Retirar USDT" de cada exchange.
WITHDRAWAL_FEE_OVERRIDES = {
    # "binance": {"TRC20": 1.0, "BEP20": 0.29},   # auto elegiría BEP20 (más barata)
    # "bybit":   {"TRC20": 1.0, "BEP20": 0.50},
    # "okx":     1.0,                              # número = misma fee en cualquier red
}

# --- Tus exchanges ----------------------------------------------------------
# Registro de los exchanges a monitorear. Para cada uno:
#   name   : id corto interno
#   label  : nombre que se muestra
#   kind   : "P2P" o "SPOT"
#   base   : exchange base, para agrupar la comisión de retiro (transferencias
#            internas dentro de la misma base no pagan fee de red)
#   direct : cliente de API directa (con profundidad real) o None
#   cy_key : clave en CriptoYa, usada como fuente (si direct=None) o fallback
#
# Directos = traen TODO el libro de anuncios (volumen + límites) => precio real
# por monto. Vía CriptoYa = un solo precio, sin profundidad.
EXCHANGES = [
    {"name": "binance", "label": "Binance P2P", "kind": "P2P", "base": "binance",
     "direct": "binance_p2p", "cy_key": "binancep2p"},
    {"name": "bybit",   "label": "Bybit P2P",   "kind": "P2P", "base": "bybit",
     "direct": "bybit_p2p",   "cy_key": "bybitp2p"},
    {"name": "okx",     "label": "OKX P2P",     "kind": "P2P", "base": "okx",
     "direct": "okx_p2p",     "cy_key": "okexp2p"},
    {"name": "bingx",   "label": "BingX P2P",   "kind": "P2P", "base": "bingx",
     "direct": None,          "cy_key": "bingxp2p"},  # firma anti-bot -> CriptoYa
    {"name": "fiwind",  "label": "Fiwind",      "kind": "SPOT", "base": "fiwind",
     "direct": None,          "cy_key": "fiwind"},    # fintech local -> CriptoYa
]

# --- Comisiones de trading para el análisis MAKER ---------------------------
# En P2P ARS normalmente es 0% tanto para taker como para maker. Si tu exchange
# te cobra algo (o querés ser conservador), ponelo acá en %. Se restan en el
# cálculo del análisis maker/taker.
P2P_TAKER_FEE_PCT = 0.0
P2P_MAKER_FEE_PCT = 0.0

# --- Histórico del spread ---------------------------------------------------
# Base SQLite donde se guardan las "fotos" del spread para ver a qué hora se abre.
HISTORY_DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "history.db")

# Cada cuánto se registra una foto (segundos). 300 = cada 5 minutos.
RECORD_INTERVAL = 300

# Monto y red FIJOS con los que se registra el histórico (para que las fotos
# sean comparables entre sí a lo largo del tiempo, sin importar lo que mires en vivo).
HISTORY_AMOUNT = 1_000_000
HISTORY_NETWORK = "TRC20"
