# -*- coding: utf-8 -*-
"""
Notificador push vía ntfy.sh (https://ntfy.sh).

ntfy es un servicio de push gratis y sin cuenta: te suscribís a un "topic" desde
la app del celular y cualquiera que haga POST a ese topic te manda una notif.

No requiere instalar nada del lado del código: solo librería estándar.

Nota técnica: los headers HTTP (Title, Tags) deben ser ASCII/latin-1, así que el
título va sin acentos. El CUERPO del mensaje sí puede llevar acentos y emojis.
Los "Tags" usan los shortcodes de ntfy (ej: rotating_light -> 🚨).
"""

import urllib.request
import urllib.error


def send(topic, message, title=None, priority=None, tags=None,
         click=None, server="https://ntfy.sh", timeout=15):
    """Envía una notificación push. Devuelve True si salió OK."""
    if not topic:
        raise ValueError("Falta el topic de ntfy (NTFY_TOPIC).")

    url = server.rstrip("/") + "/" + topic.lstrip("/")
    headers = {"Content-Type": "text/plain; charset=utf-8"}
    if title:
        headers["Title"] = title          # ASCII / latin-1
    if priority:
        headers["Priority"] = str(priority)  # 1..5 o min/low/default/high/urgent
    if tags:
        headers["Tags"] = tags             # ej: "rotating_light,moneybag"
    if click:
        headers["Click"] = click           # URL al tocar la notif

    req = urllib.request.Request(
        url, data=message.encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return 200 <= r.status < 300
    except urllib.error.URLError as e:
        raise RuntimeError("No se pudo enviar a ntfy: %s" % e)


if __name__ == "__main__":
    # Prueba rápida:  python notify.py <topic>
    import sys
    t = sys.argv[1] if len(sys.argv) > 1 else None
    ok = send(t, "Prueba de notificación 🔔\nFunciona el push.",
              title="Arbitraje USDT/ARS", tags="rotating_light", priority="high")
    print("enviado:", ok)
