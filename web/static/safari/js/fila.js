import { accion, operar } from "./api.js";
import { carrito, estado, puntoActual, vaciarCarrito } from "./estado.js";
import { icon } from "./icons.js";
import { conectarTeclado, teclado } from "./teclado.js";
import { abrirDialogo, cancelar, confirmarAccion, desdeDialogo, dinero, errorCampo, esc } from "./ui.js";

export function accesoMenu(root) {
  const punto = puntoActual();
  const ruta = `/menu/${punto.id}/`;
  const imagen = `${ruta}qr.svg`;
  const boton = document.createElement("button");
  boton.type = "button";
  boton.className = "qr-menu";
  boton.setAttribute("aria-label", "Ampliar QR del menú de " + punto.nombre);
  boton.setAttribute("aria-haspopup", "dialog");
  boton.title = "Mostrar QR del menú";
  boton.innerHTML = `<img width="46" height="46" alt="" src="${imagen}">`;
  root.append(boton);
  boton.addEventListener("click", () => {
    const local = ["localhost", "127.0.0.1", "[::1]"].includes(location.hostname);
    abrirDialogo("Menú para la fila", `<div class="cartel-menu">
      <h2>Parque Safari · ${esc(punto.nombre)}</h2>
      <strong>Arma tu pedido mientras esperas</strong>
      <img src="${imagen}" width="330" height="330" alt="QR del menú de ${esc(punto.nombre)}">
      <p>Escanea, elige tus productos y muestra tu código de seis dígitos al pagar en caja.</p>
    </div>
    ${local ? '<p class="muted">En localhost, usa «Abrir menú» en este equipo. Para escanear desde el celular, abre la caja en Vercel.</p>' : ""}
    <div class="row actions"><a class="button soft" target="_blank" rel="noopener" href="${ruta}">Abrir menú</a>
      <button type="button" data-imprimir>Imprimir QR</button></div>`, (dialog) => {
      dialog.querySelector("[data-imprimir]").onclick = () => window.print();
    }, "dialogo-menu");
  });
}

export function cargarFila(panel, sincronizar, pintar) {
  const punto = estado.punto;
  const anterior = carrito();
  abrirDialogo("Cargar pedido de la fila", `<form class="paso-layout">
    <div class="paso-principal stack">
      <h3>${icon("mapa")} ${esc(puntoActual().nombre)}</h3>
      <label>Código del cliente
        <input name="codigo" class="codigo-fila" type="text" inputmode="none" placeholder="000000"
          autocomplete="off" pattern="[0-9]{6}" maxlength="6" required autofocus>
      </label>
      <p class="muted">Ingresa los seis dígitos. Podrás revisar los productos antes de cobrar.</p>
      ${errorCampo}
      <div class="row actions">${cancelar}<button type="submit" disabled>Cargar pedido ${icon("arrow")}</button></div>
    </div>${teclado}
  </form>`, (dialog) => {
    const form = dialog.querySelector("form");
    const campo = form.elements.codigo;
    const boton = form.querySelector('[type="submit"]');
    conectarTeclado(dialog, () => campo, { conservarCeros: true });
    campo.oninput = () => {
      campo.value = campo.value.replace(/\D/g, "");
      boton.disabled = campo.value.length !== 6;
    };
    desdeDialogo(dialog, () => accion(boton, async () => {
      const codigo = campo.value;
      campo.disabled = true;
      try {
        const resultado = await operar("cargar-fila", { punto, codigo });
        if (!dialog.open || !form.isConnected || !await sincronizar()) return;
        if (!dialog.open || !form.isConnected || !panel.isConnected || carrito() !== anterior || estado.punto !== punto) return;
        const aplicar = () => {
          vaciarCarrito();
          Object.assign(carrito(), { fila: resultado.fila, codigo, lineas: resultado.lineas });
          pintar(panel);
          panel.scrollIntoView({ block: "nearest" });
        };
        const avisos = resultado.cambios.map((c) => `${c.nombre} pasó de ${dinero(c.antes)} a ${dinero(c.ahora)}.`);
        if (anterior.lineas.length) avisos.push("Se reemplazará el pedido que tienes abierto.");
        if (avisos.length) confirmarAccion("Revisa los cambios", avisos.join(" "), "Cargar pedido", aplicar);
        else {
          dialog.close();
          aplicar();
        }
      } finally {
        campo.disabled = false;
      }
    }, form));
  }, "dialogo-numero");
}
