import csv
import re
import time
import urllib.parse
import os
from playwright.sync_api import sync_playwright

# ================= CONFIGURACION =================
CIUDADES = ["Badajoz", "Merida", "Caceres", "Montijo", "Puebla de la Calzada"]

SECTORES = [
    "empresas",
    "tiendas",
    "restaurantes",
    "cafeterias",
    "peluquerias",
    "centros de estetica",
    "gimnasios",
    "clinicas",
    "dentistas",
    "fisioterapia",
    "talleres mecanicos",
    "fontaneros",
    "electricistas",
    "reformas",
    "carpinteria",
    "inmobiliarias",
    "asesorias",
    "abogados",
    "academias",
    "veterinarios",
]

BUSQUEDAS = [f"{sector} {ciudad}" for ciudad in CIUDADES for sector in SECTORES]
MAX_RESULTADOS = 30
TU_WEB_DEMO = "https://adrianalmdom24-ui.github.io/"
ARCHIVO_SALIDA = "clientes_sin_web.csv"
# =================================================

def limpiar_telefono_es(tel_raw: str) -> str:
    digitos = re.sub(r"\D", "", tel_raw)
    if digitos.startswith("34") and len(digitos) == 11:
        return digitos
    if len(digitos) == 9 and digitos[0] in ("6", "7", "8", "9"):
        return "34" + digitos
    return ""

def crear_link_whatsapp(nombre: str, telefono_es: str) -> str:
    if not telefono_es.startswith(("346", "347")):
        return ""
    mensaje = (
        f"Hola, buenas tardes. Vi la ficha de {nombre} en Google Maps y teneis muy buenas resenas, "
        f"pero note que aun no teneis pagina web propia. Me dedico al diseno web y he preparado "
        f"un ejemplo visual de como quedaria vuestra web para que os pidan cita directo por WhatsApp: "
        f"{TU_WEB_DEMO} - Si os encaja, os la dejo publicada completa en 48h por 59 euros sin compromiso. "
        f"Os gustaria echarle un ojo?"
    )
    return f"https://wa.me/{telefono_es}?text={urllib.parse.quote(mensaje)}"

def main():
    telefonos_existentes = set()
    if os.path.exists(ARCHIVO_SALIDA):
        with open(ARCHIVO_SALIDA, mode="r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f, delimiter=";")
            for row in reader:
                if row.get("Telefono"):
                    telefonos_existentes.add(row["Telefono"])

    with open(ARCHIVO_SALIDA, mode="a", newline="", encoding="utf-8-sig") as f:
        campos = ["Busqueda", "Negocio", "Valoracion", "Telefono", "Tipo", "Web_Actual", "Link_WhatsApp", "Maps_URL"]
        writer = csv.DictWriter(f, fieldnames=campos, delimiter=";")
        if os.path.getsize(ARCHIVO_SALIDA) == 0:
            writer.writeheader()

        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome", headless=False)
            context = browser.new_context(locale="es-ES")
            page = context.new_page()

            for busqueda_actual in BUSQUEDAS:
                print(f"\n--- Iniciando busqueda: {busqueda_actual} ---")
                urls_vistas = set()

                url_busqueda = f"https://www.google.com/maps/search/{urllib.parse.quote(busqueda_actual)}?hl=es"
                print(f"Abriendo Google Maps para: {busqueda_actual}...")
                page.goto(url_busqueda, timeout=60000)

                try:
                    boton_cookies = page.locator("button:has-text('Aceptar todo'), button:has-text('Accept all')").first
                    if boton_cookies.is_visible(timeout=4000):
                        boton_cookies.click()
                        time.sleep(1.5)
                except Exception:
                    pass

                page.wait_for_selector("div[role='feed']", timeout=15000)
                feed = page.locator("div[role='feed']")

                print("Cargando listado de negocios...")
                for _ in range(5): # Reducido para mayor agilidad
                    feed.evaluate("el => el.scrollTop = el.scrollHeight")
                    time.sleep(1)

                enlaces = []
                for t in page.locator("a[href*='/maps/place/']").all():
                    href = t.get_attribute("href")
                    if href and href not in urls_vistas:
                        urls_vistas.add(href)
                        enlaces.append(href)
                    if len(enlaces) >= MAX_RESULTADOS:
                        break

                print(f"Analizando {len(enlaces)} negocios encontrados para {busqueda_actual}...\n")

                for idx, link in enumerate(enlaces, start=1):
                    try:
                        page.goto(link, timeout=30000)
                        page.wait_for_selector("h1", timeout=8000)
                        time.sleep(0.5)

                        nombre = page.locator("h1").first.inner_text().strip()

                        web = ""
                        web_el = page.locator("a[data-item-id='authority']").first
                        if web_el.count() > 0:
                            web = web_el.get_attribute("href") or ""

                        es_solo_red = any(r in web.lower() for r in ["instagram.com", "facebook.com", "linktr.ee"])
                        if web and not es_solo_red:
                            # print(f"[{idx}/{len(enlaces)}] DESCARTADO (ya tiene web): {nombre}")
                            continue

                        telefono_raw = ""
                        tel_el = page.locator("button[data-item-id^='phone:']").first
                        if tel_el.count() > 0:
                            telefono_raw = tel_el.inner_text().strip()

                        telefono_limpio = limpiar_telefono_es(telefono_raw)
                        if not telefono_limpio or telefono_limpio in telefonos_existentes:
                            # print(f"[{idx}/{len(enlaces)}] DESCARTADO (sin telefono valido o duplicado): {nombre}")
                            continue

                        rating = ""
                        rating_el = page.locator("div.F7nice span[aria-hidden='true']").first
                        if rating_el.count() > 0:
                            rating = rating_el.inner_text().strip()

                        link_wa = crear_link_whatsapp(nombre, telefono_limpio)
                        tipo_contacto = "WhatsApp directo" if link_wa else "Solo fijo (llamar)"

                        nuevo_lead = {
                            "Busqueda": busqueda_actual,
                            "Negocio": nombre,
                            "Valoracion": rating,
                            "Telefono": telefono_limpio,
                            "Tipo": tipo_contacto,
                            "Web_Actual": web if web else "NINGUNA",
                            "Link_WhatsApp": link_wa,
                            "Maps_URL": link
                        }
                        writer.writerow(nuevo_lead)
                        f.flush()
                        telefonos_existentes.add(telefono_limpio)
                        print(f"[{idx}/{len(enlaces)}] + LEAD GUARDADO: {nombre} ({telefono_limpio}) -> {tipo_contacto}")

                    except Exception as e:
                        print(f"[{idx}/{len(enlaces)}] Error leyendo ficha: {e}")

            browser.close()

    print(f"\nListo. Se han procesado las busquedas y guardado en '{ARCHIVO_SALIDA}'.")
if __name__ == "__main__":
    main()