import json
import os
import re
import time
import urllib.parse
import gspread
from google.oauth2.service_account import Credentials
from playwright.sync_api import sync_playwright

# ==================== CONFIGURACION ====================
CIUDADES = ["Badajoz", "Merida", "Caceres", "Montijo", "Puebla de la Calzada"]

SECTORES = [
    "clinicas",
    "dentistas",
    "fisioterapia",
    "talleres mecanicos",
    "fontaneros",
    "electricistas",
    "reformas",
    "carpinteria",
    "peluquerias",
    "centros de estetica",
    "restaurantes",
    "inmobiliarias",
    "asesorias",
    "veterinarios",
]

BUSQUEDAS = [f"{sector} {ciudad}" for ciudad in CIUDADES for sector in SECTORES]
MAX_RESULTADOS = 30
TU_WEB_DEMO = "https://adrianalmdom24-ui.github.io/"
NOMBRE_HOJA = "Clientes Sin Web - CRM"
NOMBRE_PESTANA = "Leads"

PLATAFORMAS_EXTERNAS = (
    "doctoralia.es",
    "topdoctors.es",
    "treatwell.es",
    "booksy.com",
    "saludonnet.com",
    "isalud.com",
    "habitissimo.es",
    "cronoshare.com",
)

DOMINIOS_IGNORADOS = (
    "google.", "facebook.com", "instagram.com", "linkedin.com", "twitter.com",
    "x.com", "youtube.com", "tiktok.com", "paginasamarillas.es", "milanuncios.com",
    "wallapop.com", "infocif.es", "einforma.com", "axesor.es", "yelp.",
    "tripadvisor.", "foursquare.com", "waze.com", "bing.com", "duckduckgo.com",
)
# =======================================================


def conectar_sheets():
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]
    creds_env = os.environ.get("GOOGLE_CREDENTIALS_JSON")
    if creds_env:
        info = json.loads(creds_env)
        creds = Credentials.from_service_account_info(info, scopes=scopes)
    else:
        creds = Credentials.from_service_account_file("credenciales.json", scopes=scopes)

    gc = gspread.authorize(creds)
    sh = gc.open(NOMBRE_HOJA)
    return sh.worksheet(NOMBRE_PESTANA)


def limpiar_telefono_es(tel_raw: str) -> str:
    digitos = re.sub(r"\D", "", tel_raw)
    if digitos.startswith("34") and len(digitos) == 11:
        return digitos
    if len(digitos) == 9 and digitos[0] in ("6", "7", "8", "9"):
        return "34" + digitos
    return ""


def detectar_plataforma(url: str) -> str:
    dominio = urllib.parse.urlparse(url).netloc.lower()
    for plat in PLATAFORMAS_EXTERNAS:
        if plat in dominio:
            return plat
    return ""


def revisar_web_externa(context, nombre: str, ciudad: str) -> tuple[str, str]:
    """
    Devuelve (estado, detalle):
    - ("WEB_PROPIA", url) si ya tiene web propia
    - ("PLATAFORMA", nombre_plataforma) si solo usa Doctoralia/Booksy/etc.
    - ("NINGUNA", "") si no tiene nada
    """
    query = urllib.parse.quote(f'"{nombre}" {ciudad}')
    url = f"https://html.duckduckgo.com/html/?q={query}"
    page_check = context.new_page()
    plataforma_detectada = ""
    try:
        page_check.goto(url, timeout=10000)
        enlaces = page_check.locator("a.result__a").all()[:5]
        for a in enlaces:
            href = a.get_attribute("href") or ""
            if "uddg=" in href:
                parsed = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
                href = parsed.get("uddg", [""])[0]
            if not href.startswith("http"):
                continue

            plat = detectar_plataforma(href)
            if plat:
                if not plataforma_detectada:
                    plataforma_detectada = plat
                continue

            dominio = urllib.parse.urlparse(href).netloc.lower()
            if dominio and not any(ign in dominio for ign in DOMINIOS_IGNORADOS):
                return ("WEB_PROPIA", href)
    except Exception:
        pass
    finally:
        page_check.close()

    if plataforma_detectada:
        return ("PLATAFORMA", plataforma_detectada)
    return ("NINGUNA", "")


def main():
    ws = conectar_sheets()
    registros = ws.get_all_records()
    telefonos_guardados = {str(r.get("Telefono", "")).strip() for r in registros if r.get("Telefono")}
    urls_guardadas = {str(r.get("Maps_URL", "")).strip() for r in registros if r.get("Maps_URL")}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(locale="es-ES")
        page = context.new_page()

        for busqueda_actual in BUSQUEDAS:
            print(f"\n--- Buscando: {busqueda_actual} ---")
            query_encoded = urllib.parse.quote(busqueda_actual)
            try:
                page.goto(f"https://www.google.com/maps/search/{query_encoded}", timeout=30000)
            except Exception as e:
                print(f"Error cargando '{busqueda_actual}': {e}")
                continue

            try:
                boton_cookies = page.locator("button:has-text('Aceptar todo')").first
                if boton_cookies.is_visible(timeout=3000):
                    boton_cookies.click()
                    time.sleep(1)
            except Exception:
                pass

            enlaces = []
            intentos_scroll = 0
            while len(enlaces) < MAX_RESULTADOS and intentos_scroll < 12:
                for item in page.locator("a[href*='/maps/place/']").all():
                    href = item.get_attribute("href")
                    if href and href not in enlaces:
                        enlaces.append(href)
                    if len(enlaces) >= MAX_RESULTADOS:
                        break
                try:
                    page.locator("div[role='feed']").first.evaluate("el => el.scrollBy(0, 1500)")
                except Exception:
                    page.mouse.wheel(0, 1500)
                time.sleep(1.5)
                intentos_scroll += 1

            ciudad_actual = busqueda_actual.split()[-1]

            for idx, link in enumerate(enlaces, start=1):
                if link in urls_guardadas:
                    continue

                try:
                    page.goto(link, timeout=15000)
                    page.wait_for_selector("h1", timeout=8000)
                    time.sleep(1)

                    nombre = page.locator("h1").first.inner_text().strip()
                    if not nombre:
                        continue

                    # Comprobar boton web en la ficha de Google Maps
                    plataforma_ficha = ""
                    web_btn = page.locator("a[data-item-id='authority']").first
                    if web_btn.count() > 0:
                        href_ficha = web_btn.get_attribute("href") or ""
                        plataforma_ficha = detectar_plataforma(href_ficha)
                        if not plataforma_ficha:
                            # Tiene web propia en Google Maps -> descartar
                            continue

                    tel_loc = page.locator("button[data-item-id^='phone:tel:']").first
                    if tel_loc.count() == 0:
                        continue

                    tel_attr = tel_loc.get_attribute("data-item-id") or ""
                    telefono_limpio = limpiar_telefono_es(tel_attr)
                    if not telefono_limpio or telefono_limpio in telefonos_guardados:
                        continue

                    estado_web, detalle_web = revisar_web_externa(context, nombre, ciudad_actual)
                    if estado_web == "WEB_PROPIA":
                        print(f"[{idx}/{len(enlaces)}] - Descartado (tiene web oculta: {detalle_web})")
                        continue

                    plataforma_final = plataforma_ficha or (detalle_web if estado_web == "PLATAFORMA" else "")
                    valor_columna_web = f"Plataforma ({plataforma_final})" if plataforma_final else "NO"

                    valoracion = ""
                    try:
                        val_loc = page.locator("div.F7nice span[aria-hidden='true']").first
                        if val_loc.count() > 0:
                            valoracion = val_loc.inner_text().strip()
                    except Exception:
                        pass

                    es_movil = telefono_limpio[2] in ("6", "7")
                    if es_movil:
                        tipo = "WhatsApp directo"
                        if plataforma_final:
                            mensaje = (
                                f"Hola, buenas. Vi la ficha de {nombre} en Google Maps y tenéis "
                                f"muy buenas reseñas. Me fijé en que ahora mismo solo usáis plataformas externas "
                                f"donde os muestran a la competencia al lado y tenéis pagos mensuales. "
                                f"Me dedico al diseño web para negocios locales y he preparado un ejemplo "
                                f"de cómo quedaría vuestra propia web (pago único desde 59 €, sin cuotas mensuales): "
                                f"{TU_WEB_DEMO}\n\n"
                                f"Nos adaptamos a lo que necesitéis sin compromiso. ¿Os gustaría echarle un vistazo?"
                            )
                        else:
                            mensaje = (
                                f"Hola, buenas. Vi la ficha de {nombre} en Google Maps y tenéis "
                                f"muy buenas reseñas, pero noté que aún no tenéis página web propia. "
                                f"Me dedico al diseño web para negocios locales y he preparado un ejemplo "
                                f"de cómo quedaría vuestra web (pago único desde 59 €, sin cuotas mensuales): "
                                f"{TU_WEB_DEMO}\n\n"
                                f"Nos adaptamos a lo que necesite cada negocio sin compromiso. ¿Os gustaría echarle un vistazo?"
                            )
                        link_wa = f"https://wa.me/{telefono_limpio}?text={urllib.parse.quote(mensaje)}"
                    else:
                        tipo = "Solo fijo (llamar)"
                        link_wa = ""

                    ws.append_row(
                        [
                            busqueda_actual,
                            nombre,
                            valoracion,
                            telefono_limpio,
                            tipo,
                            valor_columna_web,
                            "Pendiente",
                            link_wa,
                            link,
                        ],
                        value_input_option="USER_ENTERED",
                    )

                    telefonos_guardados.add(telefono_limpio)
                    urls_guardadas.add(link)
                    print(f"[{idx}/{len(enlaces)}] + GUARDADO EN SHEETS: {nombre} ({telefono_limpio}) [{valor_columna_web}]")

                except Exception as e:
                    print(f"[{idx}/{len(enlaces)}] Error leyendo ficha: {e}")

        browser.close()


if __name__ == "__main__":
    main()
