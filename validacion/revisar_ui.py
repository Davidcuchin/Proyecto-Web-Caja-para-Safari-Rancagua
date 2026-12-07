"""Comprueba la interfaz autenticada y guarda capturas del entorno local."""
import argparse
from getpass import getpass
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

RESOLUCIONES = [(1366, 768), (1024, 768), (1600, 1000), (1920, 1080), (390, 844)]


def entrar(page, url, usuario, clave, codigo):
    page.goto(url)
    page.get_by_label("Usuario", exact=True).fill(usuario)
    page.get_by_label("Contraseña", exact=True).fill(clave)
    if codigo:
        page.get_by_label("Código de autenticación").fill(codigo)
    page.get_by_role("button", name="Ingresar").click()
    expect(page.get_by_role("heading", name="Nueva venta", exact=True)).to_be_visible()


def armar_pedido(page):
    page.get_by_role("button", name="Agregar Hamburguesa Safari, $5.000").click()
    page.get_by_role("button", name="Agregar Bebida, $1.500").click()
    expect(page.locator("[data-total]")).to_have_text("$6.500")
    page.wait_for_function("Array.from(document.images).every(img => img.complete && img.naturalWidth > 0)")


def verificar_pantallas(page, salida):
    for ancho, alto in RESOLUCIONES:
        page.set_viewport_size({"width": ancho, "height": alto})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (ancho, alto)
        for control in page.locator(".product, .quantity button, .remove, [data-revisar]").all():
            medidas = control.bounding_box()
            assert min(medidas["width"], medidas["height"]) >= 44, (ancho, medidas)
        if ancho >= 1024:
            for selector in [".order-actions", "[data-revisar]"]:
                caja = page.locator(selector).bounding_box()
                assert caja["y"] + caja["height"] <= alto, (ancho, selector, caja)
        page.screenshot(path=salida / f"venta_{ancho}x{alto}.png", full_page=ancho < 801, animations="disabled")
    page.set_viewport_size({"width": 1366, "height": 768})


def verificar_flujo(page, salida):
    page.get_by_role("link", name="Caja", exact=True).click()
    expect(page.get_by_role("heading", name="Jornada común", exact=True)).to_be_visible()
    abrir_jornada = page.get_by_role("button", name="Abrir jornada común")
    if abrir_jornada.is_visible() and abrir_jornada.is_enabled():
        abrir_jornada.click()
        expect(page.get_by_label("Fondo inicial verificado")).to_be_enabled()
    abrir_caja = page.get_by_role("button", name="Abrir mi caja")
    if abrir_caja.is_visible() and abrir_caja.is_enabled():
        page.get_by_label("Fondo inicial verificado").fill("10000")
        abrir_caja.click()
    expect(page.get_by_label("Efectivo contado")).to_be_visible()
    page.screenshot(path=salida / "caja.png")
    page.get_by_role("link", name="Venta", exact=True).click()
    page.get_by_role("button", name="Revisar y confirmar").click()
    contexto = page.get_by_role("dialog", name="Modalidad y operación")
    expect(contexto.get_by_role("button", name="Continuar")).to_be_disabled()
    contexto.get_by_role("radio", name="Retiro en barra").check()
    contexto.get_by_role("radio", name="Venta", exact=True).check()
    contexto.get_by_role("button", name="Continuar").click()
    dialogo = page.get_by_role("dialog")
    expect(dialogo.get_by_role("heading", name="Revisar operación")).to_be_visible()
    dialogo.get_by_role("radio", name="Efectivo", exact=True).check()
    expect(dialogo.get_by_label("Efectivo recibido")).to_have_value("")
    for numero in "6000":
        dialogo.get_by_role("button", name=numero, exact=True).click()
    expect(dialogo.get_by_role("button", name="Confirmar operación")).to_be_disabled()
    dialogo.get_by_role("button", name="Limpiar").click()
    for numero in "10000":
        dialogo.get_by_role("button", name=numero, exact=True).click()
    expect(dialogo.get_by_text("Vuelto: $3.500")).to_be_visible()
    page.screenshot(path=salida / "revision_venta.png")
    dialogo.get_by_role("button", name="Confirmar operación").click()
    encabezado = dialogo.get_by_role("heading", name=r"Detalle del pedido", exact=False)
    expect(encabezado).to_be_visible()
    numero = encabezado.inner_text().split()[-1]
    expect(dialogo.get_by_text(f"{numero}-COMPROBANTE")).to_be_visible()
    page.screenshot(path=salida / "confirmacion_venta.png")
    dialogo.get_by_role("button", name="Nueva venta").click()
    page.get_by_role("link", name="Entregas", exact=True).click()
    expect(page.get_by_role("heading", name=f"Pedido {numero}", exact=True)).to_be_visible()
    page.screenshot(path=salida / "entregas.png")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000/")
    parser.add_argument("--usuario", default="ana")
    parser.add_argument("--salida", type=Path, default=Path("../informe-evaluacion-3/figuras"))
    parser.add_argument("--flujo", action="store_true", help="Abre caja y crea una venta en una base local descartable.")
    args = parser.parse_args()
    origen = urlsplit(args.url)
    if origen.scheme not in {"http", "https"} or origen.hostname not in {"127.0.0.1", "localhost", "::1"}:
        parser.error("Selecciona una instancia local de prueba.")
    clave = getpass("Contraseña local del cajero: ")
    codigo = getpass("Código MFA si corresponde, o Enter: ")
    args.salida.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1366, "height": 768})
            errores = []
            page.on("pageerror", lambda error: errores.append(str(error)))
            entrar(page, args.url, args.usuario, clave, codigo)
            armar_pedido(page)
            verificar_pantallas(page, args.salida)
            if args.flujo:
                verificar_flujo(page, args.salida)
            assert not errores, errores
        finally:
            browser.close()
    print(f"Interfaz verificada. Figuras en {args.salida.resolve()}")


if __name__ == "__main__":
    main()
