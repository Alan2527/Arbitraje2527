# -*- coding: utf-8 -*-
"""
Orquestador del modo híbrido.

Junta los libros de todos los exchanges configurados:
  - Si tiene cliente directo -> lo usa (profundidad real). Si falla, cae a
    CriptoYa automáticamente y lo marca como "fallback".
  - Si no tiene directo -> usa CriptoYa (precio único).

Los fetch directos corren en paralelo (threads) para que sea rápido.
"""

from concurrent.futures import ThreadPoolExecutor, as_completed

import config
import sources
from models import ExchangeBook


def _build_direct(spec):
    """Intenta el cliente directo; si falla devuelve None (para caer a CriptoYa)."""
    fn = sources.DIRECT_CLIENTS.get(spec["direct"])
    if not fn:
        return None
    try:
        buy_ads, sell_ads = fn()
        if not buy_ads and not sell_ads:
            return None
        return ExchangeBook(spec["name"], spec["label"], spec["kind"], spec["base"],
                            "directo", buy_ads, sell_ads)
    except Exception as e:
        # Guardamos el error para anexarlo cuando construyamos el fallback.
        return ("error", "%s: %s" % (type(e).__name__, e))


def _build_criptoya(spec, raw, source="criptoya", error=None):
    buy_ads, sell_ads = sources.criptoya_ads(raw, spec["cy_key"])
    return ExchangeBook(spec["name"], spec["label"], spec["kind"], spec["base"],
                        source, buy_ads, sell_ads, error=error)


def gather_books():
    """Devuelve (books, warnings). books = lista de ExchangeBook."""
    warnings = []

    # 1) CriptoYa una sola vez (sirve para spot, BingX y como fallback).
    try:
        raw = sources.criptoya_raw()
    except Exception as e:
        raw = {}
        warnings.append("CriptoYa no respondió (%s). Las fuentes que dependen de "
                        "él quedan vacías." % type(e).__name__)

    # 2) Fetch directos en paralelo.
    direct_specs = [s for s in config.EXCHANGES if s["direct"]]
    results = {}
    if direct_specs:
        with ThreadPoolExecutor(max_workers=len(direct_specs)) as ex:
            futs = {ex.submit(_build_direct, s): s for s in direct_specs}
            for fut in as_completed(futs):
                spec = futs[fut]
                try:
                    results[spec["name"]] = fut.result()
                except Exception as e:
                    results[spec["name"]] = ("error", str(e))

    # 3) Armar la lista final, resolviendo fallbacks.
    books = []
    for spec in config.EXCHANGES:
        if spec["direct"]:
            res = results.get(spec["name"])
            if isinstance(res, ExchangeBook):
                books.append(res)
            else:
                # Falló o vino vacío -> fallback a CriptoYa.
                err = res[1] if isinstance(res, tuple) else "sin datos"
                warnings.append("%s: API directa no disponible (%s). Usando CriptoYa."
                                % (spec["label"], err))
                books.append(_build_criptoya(spec, raw, source="fallback", error=err))
        else:
            books.append(_build_criptoya(spec, raw))

    return books, warnings
