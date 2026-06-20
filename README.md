# Scanner de Arbitraje USDT/ARS — híbrido + depth-aware

Sistema que mira **varias exchanges a la vez** y te dice:

1. 🟢 **Dónde COMPRAR USDT más barato** — *precio promedio real para TU monto*.
2. 🔴 **Dónde VENDER USDT más caro** — *idem, precio promedio real*.
3. 💱 **Las mejores rutas de arbitraje neto** — comprar en una exchange,
   transferir a otra y vender — **descontando todas las comisiones**, incluida
   la **comisión de transferencia entre exchanges** (comisión de red).

### Las dos ideas clave

- **Híbrido:** los precios se traen **directo de la API P2P** de Binance, Bybit
  y OKX (con volumen y límites de cada anuncio). BingX y Fiwind, que no exponen
  una API pública usable, se traen vía el agregador **CriptoYa**.
- **Depth-aware (precio real por monto):** en vez del precio de la primera punta,
  el sistema **camina los anuncios** hasta llenar tu presupuesto y calcula el
  **precio promedio ponderado real**. Así no te engaña un anuncio carísimo de
  baratísimo con solo 5 USDT de volumen.

Exchanges monitoreados: **Binance, Bybit, OKX, BingX, Fiwind** (editables en
[`config.py`](config.py)).

---

## Cómo se usa

### 🌐 Dashboard web (recomendado)

```bash
python server.py        # abre http://localhost:8000 en el navegador solo
python server.py --port 9000
```

Dashboard en vivo con auto-refresh, controles de presupuesto/red, filtro
Todas / P2P / Spot, badges de fuente (API directa vs CriptoYa) y una tarjeta
destacada con la mejor oportunidad del momento. Tiene tres pestañas:
**📊 En vivo**, **🎯 Puntas & Maker** y **🕒 Histórico del spread**.

**🎯 Puntas & Maker:** consulta a demanda las puntas (mejor ask y mejor bid) de
cada exchange con su volumen y spread interno, y analiza el arbitraje **entrando
como maker** (posteando tu orden) en vez de taker. Para cada ruta muestra el
neto % en 4 variantes (Taker/Taker, Maker en compra, Maker en venta, Maker/Maker)
y te recomienda dónde conviene ser maker. Clave: muchas veces como taker no hay
arbitraje, pero como **maker/maker** sí (cobrás el spread en vez de pagarlo), a
cambio de riesgo de ejecución. Maker solo aplica a P2P.

Mientras el servidor está abierto, **registra solo** una foto del spread cada
~5 minutos (configurable en `RECORD_INTERVAL`). La pestaña Histórico muestra la
evolución en el tiempo y, sobre todo, el **spread promedio por hora del día**
→ para ver **a qué hora se abre la oportunidad**.

**🔔 Alerta sonora:** en la barra de controles podés activar una alerta que
**suena** (y cambia el título de la pestaña) cuando la mejor ruta supera el
neto % que definís. Suena una sola vez al abrirse (no spamea) y se re-arma
cuando el spread baja. Necesita auto-refresh activo y un primer clic en 🔔 o en
"activar" para que el navegador habilite el audio. La config se recuerda sola.

### 🕒 Registrador headless (opcional)

Si querés acumular histórico sin tener el dashboard abierto:

```bash
python collector.py                # una foto cada 5 min (config.RECORD_INTERVAL)
python collector.py --interval 60  # cada 60 seg
python collector.py --once         # una sola foto y sale
```

Los datos se guardan en `history.db` (SQLite). El dashboard y el collector
comparten la misma base, así que podés mirar en el dashboard lo que registró
el collector.

### 🔔 Push al celular con la PC apagada (ntfy + GitHub Actions)

Para recibir avisos en el celular **sin tener la compu prendida**, el escaneo
corre en la nube (GitHub Actions, cron cada 15 min) y te manda un push por
**ntfy.sh** cuando se abre una oportunidad sobre tu umbral. Guía completa paso a
paso en **[DEPLOY.md](DEPLOY.md)**.

Probarlo localmente (PowerShell):

```powershell
$env:NTFY_TOPIC="mi-topic"; python alert_runner.py
$env:NTFY_TOPIC="mi-topic"; $env:MIN_NET_PCT="-99"; python alert_runner.py   # fuerza un aviso de prueba
```

### 💻 Consola (CLI)

```bash
python main.py
python main.py --amount 500000   # presupuesto para el cálculo
python main.py --network BEP20   # red de transferencia (default TRC20)
python main.py --watch 30        # se refresca solo cada 30 seg
python main.py --only-spot | --only-p2p
```

No requiere instalar nada ni API keys: usa solo la librería estándar de Python.

---

## Cómo funciona

- **Fuentes de precio (híbrido):**
  - **Directo (con profundidad):** API P2P de Binance, Bybit y OKX → libro
    completo de anuncios con precio, volumen disponible y límites.
  - **CriptoYa (precio único):** BingX (tiene firma anti-bot) y Fiwind (fintech
    local sin API limpia). Se modelan como un único precio sin profundidad.
  - Si una API directa falla, cae **automáticamente** a CriptoYa y lo marca como
    `fallback`.

- **Precio promedio real (depth-aware):** para tu presupuesto, se suman anuncios
  desde el más conveniente hasta cubrir el monto. El precio que se muestra es el
  **promedio ponderado**, no la mejor punta. Si no hay liquidez suficiente, se
  marca `parcial ⚠`.

- **Comisión de transferencia (lo que pediste):** mover USDT de una exchange a
  otra cuesta un cargo **fijo en USDT** que cobra la exchange **origen** y depende
  de la **red** (TRC20 ≈ 1 USDT, BEP20 ≈ 0,5, ERC20 ≈ 5+). Cada ruta lo descuenta.
  Se configura en [`config.py`](config.py).

- **Red automática:** con la red en **`auto`** (default), el sistema elige para
  cada ruta la red **más barata** disponible para el exchange origen. Podés fijar
  qué redes soporta cada exchange (y su fee real) en `WITHDRAWAL_FEE_OVERRIDES`,
  para que `auto` elija solo entre las que realmente podés usar.

- **Movimientos internos sin fee:** si comprás y vendés dentro de la misma base
  (ej: Binance spot ↔ Binance P2P), no hay transferencia on-chain → fee 0.

### La cuenta de cada ruta

```
USDT comprados   = caminar libro de compra de A con tu presupuesto ARS
USDT tras retiro = USDT comprados - comisión_red (USDT)
ARS recibidos    = caminar libro de venta de B con esos USDT
Ganancia neta    = ARS recibidos - presupuesto_ARS
```

---

## ⚠️ Importante (leer antes de operar con plata real)

- **Las comisiones de retiro en [`config.py`](config.py) son ESTIMADAS.** Cambian
  seguido. Verificá el valor real en *"Retirar USDT"* de cada exchange y
  actualizá `WITHDRAWAL_FEE_OVERRIDES`.
- **Volumen y reputación:** el depth-aware ya filtra el espejismo de la punta,
  pero igual revisá en P2P los límites por operación y la reputación del
  anunciante antes de operar.
- **Los precios se mueven:** entre comprar, transferir (la red tarda minutos) y
  vender, el precio puede cambiar. El spread es una foto del momento.
- **P2P implica un tercero:** cobrar/pagar por transferencia bancaria tiene su
  propio riesgo y tiempos.
- Esto es una **herramienta informativa**, no ejecuta operaciones ni mueve fondos.

---

## Estructura

| Archivo | Qué hace |
|---|---|
| [`config.py`](config.py) | Exchanges a monitorear + comisiones de retiro. **Lo único que tocás normalmente.** |
| [`models.py`](models.py) | `Ad`, `ExchangeBook` y la lógica de profundidad (`cost_to_buy` / `revenue_to_sell`). |
| [`sources.py`](sources.py) | Clientes de red: APIs P2P directas de Binance/Bybit/OKX + adaptador CriptoYa. |
| [`aggregator.py`](aggregator.py) | Junta todo en paralelo y resuelve los fallbacks. |
| [`arbitrage.py`](arbitrage.py) | Rankings de compra/venta y rutas netas (depth-aware). |
| [`maker.py`](maker.py) | Análisis de puntas y arbitraje maker/taker (4 variantes por ruta). |
| [`criptoya.py`](criptoya.py) | Cliente CriptoYa original (lo usa la versión simple; opcional). |
| [`history.py`](history.py) | Histórico del spread en SQLite + consultas (serie temporal y por hora). |
| [`collector.py`](collector.py) | Registrador headless del histórico (loop). |
| [`server.py`](server.py) + [`dashboard.html`](dashboard.html) | Dashboard web (pestañas En vivo / Histórico) + alerta sonora. |
| [`main.py`](main.py) | Interfaz de consola (CLI). |
| [`notify.py`](notify.py) | Notificador push vía ntfy.sh. |
| [`alert_runner.py`](alert_runner.py) | Escaneo + alerta headless (corre en la nube). |
| [`.github/workflows/arbitraje.yml`](.github/workflows/arbitraje.yml) | Cron de GitHub Actions (push con la PC apagada). Ver [DEPLOY.md](DEPLOY.md). |

---

## Ideas para extender

- Filtrar anuncios P2P por método de pago o reputación mínima del anunciante.
- Modelar mejor los límites mínimos por operación en P2P.
- Exportar el histórico a CSV / gráficos por día de la semana.
