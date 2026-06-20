# 🔔 Notificaciones push al celular (con la PC apagada)

Esto hace que **GitHub Actions** corra el escaneo en la nube cada 15 minutos y,
cuando se abre una oportunidad sobre tu umbral, te llegue un **push al celular**
vía **ntfy.sh** — sin tener la compu prendida.

Tiempo de setup: ~10 minutos, una sola vez.

---

## Paso 1 — App ntfy en el celular y elegir tu topic

1. Instalá la app **ntfy** (Play Store / App Store).
2. Inventá un **topic** difícil de adivinar, por ejemplo:
   `alan-arbitraje-usdt-7h3k9x` (poné algo random; quien sepa el topic ve tus avisos).
3. En la app: **+** → **Subscribe to topic** → escribí ese mismo nombre → Subscribe.
4. Probalo: abrí en el navegador `https://ntfy.sh/TU-TOPIC` o desde una terminal:
   ```bash
   curl -d "hola" ntfy.sh/TU-TOPIC
   ```
   Si te llega al celular, ✅ andás bien.

---

## Paso 2 — Subir el proyecto a GitHub

> **Recomendación:** hacé el repo **público**. No hay nada sensible (el topic va
> en *Secrets*, no en el código) y los repos públicos tienen minutos de Actions
> **ilimitados**. En repos privados, correr cada 15 min se pasa de los 2000
> min/mes gratis (ahí subí el cron a `*/30 * * * *` en
> [`.github/workflows/arbitraje.yml`](.github/workflows/arbitraje.yml)).

Desde la carpeta del proyecto (PowerShell):

```powershell
cd C:\Users\alanh\Desktop\arbitraje-usdt
git init
git add .
git commit -m "Scanner de arbitraje USDT/ARS"
```

Creá un repo nuevo en https://github.com/new (sin README), y después:

```powershell
git remote add origin https://github.com/TU-USUARIO/arbitraje-usdt.git
git branch -M main
git push -u origin main
```

> Los archivos de runtime (`state.json`, `history.db`) ya están en `.gitignore`,
> no se suben.

---

## Paso 3 — Cargar tu topic como Secret

En el repo de GitHub:

1. **Settings** → **Secrets and variables** → **Actions** → pestaña **Secrets**.
2. **New repository secret**:
   - Name: `NTFY_TOPIC`
   - Secret: tu topic (ej. `alan-arbitraje-usdt-7h3k9x`)
3. **Add secret**.

---

## Paso 4 — (Opcional) Ajustar parámetros

En la misma pantalla, pestaña **Variables** → **New repository variable**. Todas
son opcionales (tienen default):

| Variable | Default | Qué es |
|---|---|---|
| `MIN_NET_PCT` | `0.5` | Umbral % para la alerta **taker** (ejecución segura) |
| `MIN_MAKER_PCT` | `0.8` | Umbral % para la alerta **maker** (mejor precio, riesgo de no llenarse) |
| `MAKER_ALERTS` | `1` | `0`/`off` desactiva las alertas maker |
| `AMOUNT_ARS` | `1000000` | Presupuesto en ARS para el cálculo |
| `NETWORK` | `auto` | Red de transferencia (`auto` = la más barata por ruta, o fijá `TRC20`/`BEP20`) |
| `COOLDOWN_MIN` | `60` | Mínimos minutos entre avisos del mismo tipo |

Recibís **dos tipos de push**: 🚨 *TAKER* (tomás ofertas, ejecución inmediata) y
🎯 *MAKER* (posteás tu orden, mejor precio pero puede no llenarse). Cada uno con
su umbral y su cooldown propio.

---

## Paso 5 — Probar que funciona

1. En el repo: pestaña **Actions**.
2. Si pide habilitar workflows, **aceptá**.
3. Elegí **Alerta Arbitraje USDT/ARS** → **Run workflow** (corre a mano, sin esperar el cron).
4. Mirá el log del paso *"Escanear y alertar"*: dice el mejor neto % y si notificó.
5. Para forzar un push de prueba: poné temporalmente la variable `MIN_NET_PCT` en
   `-99`, corré el workflow, y debería llegarte la notif. Después volvé a `0.5`.

Listo. A partir de ahí corre solo cada 15 minutos. 🎉

---

## Notas importantes

- **Demoras del cron:** los schedules de GitHub Actions pueden atrasarse algunos
  minutos (a veces 5–15) según la carga de GitHub. Para alertas de arbitraje está
  perfecto (las ventanas duran un rato).
- **Inactividad:** GitHub **pausa** los workflows con cron si el repo no tiene
  actividad por 60 días. Si pasa, entrá a Actions y reactivalo (o hacé un commit).
- **Anti-spam:** te avisa cuando se abre y, si sigue abierto, te recuerda como
  mucho cada `COOLDOWN_MIN` minutos. Cuando cierra y se vuelve a abrir, avisa de nuevo.
- **Privacidad del topic:** cualquiera que conozca tu topic de ntfy puede ver tus
  avisos. Usá un nombre largo y random. (Si querés más control, ntfy permite
  self-host y tokens, pero para esto alcanza con un topic secreto.)
