import { accesoMenu, cargarFila } from "../fila.js";
import { accion, ErrorRed, operar } from "../api.js";
import { simularCajon } from "../cajon.js";
import { icon } from "../icons.js";
import { tipos } from "../dominio.js";
import {
  buscar, carrito, cajaAbierta, cajaPropia, catalogoActual, datosPedido, detalleCarrito,
  estado, invalidarPrecio, ofertaCompleta, pedidoEnMesa, puntoActual,
  solicitudDeLinea, sumar, usuarioActual, vaciarCarrito,
} from "../estado.js";
import {
  abrirDialogo, avisar, cancelar, confirmarAccion, desdeDialogo, dinero, errorCampo, esc,
  insignia, mostrarError, normalizar, opcion, opciones, titulo, vacio,
} from "../ui.js";

import { abrirNumero, conectarTeclado, teclado } from "../teclado.js";

const ordenes = { popular: "Más vendidos", nombre: "Nombre A–Z", menor: "Menor precio", mayor: "Mayor precio" };
const categorias = { "": "Todos", elaborado: "Cocina", terminado: "Barra", actividad: "Actividades" };
const etiquetas = { elaborado: "Preparación en cocina", terminado: "Entrega en barra", actividad: "Actividad" };
const fechaComprobante = new Intl.DateTimeFormat("es-CL", {
  dateStyle: "short", timeStyle: "short", timeZone: "America/Santiago",
});

function productosFiltrados() {
  const { busqueda, categoria, orden } = estado.catalogo;
  const comparadores = {
    popular: (a, b) => b.ranking - a.ranking,
    nombre: (a, b) => a.nombre.localeCompare(b.nombre, "es-CL"),
    menor: (a, b) => a.precio - b.precio,
    mayor: (a, b) => b.precio - a.precio,
  };
  return catalogoActual().filter((o) => (!categoria || o.tipo === categoria)
    && normalizar(o.nombre).includes(normalizar(busqueda.trim()))).sort(comparadores[orden]);
}

function tarjeta(oferta) {
  const visual = oferta.imagen
    ? `<img src="${new URL(`../../img/productos/${oferta.imagen}`, import.meta.url).href}" alt="" width="150" height="140">`
    : icon("box");
  return `<button type="button" class="product" data-producto="${esc(oferta.id)}" aria-label="Agregar ${esc(oferta.nombre)}, ${dinero(oferta.precio)}">
    <span class="product-visual">${visual}</span><span class="product-body">
      <small>${icon(oferta.tipo === "elaborado" ? "cocina" : "box")}${etiquetas[oferta.tipo] ?? tipos[oferta.tipo]}</small><strong class="product-name">${esc(oferta.nombre)}</strong>
      <span class="product-bottom"><b class="product-price">${dinero(oferta.precio)}</b><span class="product-add">${icon("plus")}</span></span>
    </span></button>`;
}

function filaPedido(linea, deFila) {
  const id = esc(linea.oferta);
  const nombre = esc(linea.nombre);
  const separadas = linea.preparaciones?.length ?? 0;
  const cantidadFija = separadas ? "disabled" : "";
  const miniatura = linea.imagen
    ? `<img src="${new URL(`../../img/productos/${linea.imagen}`, import.meta.url).href}" alt="" width="39" height="39">`
    : icon("box");
  const precio = { aprobado: "Precio autorizado", pendiente: "Precio solicitado" }[linea.especial] || "Precio especial";
  return `<div class="order-line" data-linea="${id}">
    <div class="line-title"><span class="line-visual">${miniatura}</span><strong>${nombre}</strong>
      <button class="remove" type="button" data-quitar data-foco="quitar-${id}" aria-label="Quitar ${nombre}">${icon("close")}</button>
    </div>
    <div class="line-summary">
      <div class="quantity">
        <button type="button" data-cantidad="-1" data-foco="menos-${id}" aria-label="Restar ${nombre}" ${cantidadFija}>${icon("minus")}</button>
        <button class="quantity-value" type="button" data-numero data-foco="unidades-${id}" aria-label="Cantidad de ${nombre}, ${linea.cantidad}" ${cantidadFija}>${linea.cantidad}</button>
        <button type="button" data-cantidad="1" data-foco="mas-${id}" aria-label="Sumar ${nombre}" ${cantidadFija}>${icon("plus")}</button>
      </div>
      ${deFila ? "<span></span>" : `<button class="quiet price-action" type="button" data-precio data-foco="precio-${id}" ${linea.activo ? "" : "disabled"}>${icon("tag")}<span>${precio}</span></button>`}
      <b data-subtotal>${dinero(linea.subtotal)}</b>
    </div>
    ${linea.tipo === "elaborado" ? `<div class="notas-linea">
      ${separadas ? "" : `<button class="soft observacion-accion" type="button" data-editar-nota
        data-foco="observacion-${id}" aria-haspopup="dialog" aria-label="Observaciones de ${nombre}">
        <span>Observaciones${linea.nota ? `<small>${esc(linea.nota)}</small>` : ""}</span>${icon("arrow")}</button>`}
      <div><button class="quiet" type="button" data-separar data-foco="preparaciones-${id}" ${linea.cantidad < 2 ? "hidden" : ""}>
        ${separadas ? `Editar ${separadas} preparaciones` : "Separar preparaciones"}</button></div>
    </div>` : ""}
  </div>`;
}

function actualizarImportes(panel, detalle) {
  const cantidad = sumar(detalle, (linea) => linea.cantidad);
  panel.querySelector("[data-contador]").textContent = `${cantidad} ${cantidad === 1 ? "unidad" : "unidades"}`;
  panel.querySelector("[data-total]").textContent = dinero(sumar(detalle, (linea) => linea.subtotal));
}

function pintarPedido(panel) {
  const pedido = carrito();
  if (!puntoActual()?.mesas) pedido.modalidad = "retiro";
  const detalle = detalleCarrito(pedido);
  const cajero = usuarioActual().rol === "cajero";
  const activo = document.activeElement;
  const foco = panel.contains(activo) ? activo.dataset.foco : null;
  const scroll = panel.querySelector(".order-lines")?.scrollTop ?? 0;

  panel.innerHTML = `<div class="between order-head"><h2 id="titulo-pedido">Tu pedido</h2><span class="badge" data-contador></span></div>
    ${cajero ? `<button type="button" class="cargar-fila" data-cargar-fila aria-haspopup="dialog">
      ${icon("teclado")}${pedido.fila ? "Fila · " + pedido.codigo + " · Cambiar" : "Cargar pedido de la fila"}${icon("arrow")}
    </button>` : ""}
    <div class="order-lines">${detalle.length ? detalle.map((l) => filaPedido(l, pedido.fila)).join("") : vacio("Agrega productos para comenzar.")}</div>
    <div class="order-flow">
      <div class="checkout"><div class="total">${pedido.operacion === "interno" ? "Total de consumo" : "Total a pagar"}
        <strong data-total></strong></div>
        ${cajero
          ? `<button type="button" data-revisar ${detalle.length ? "" : "disabled"}>Revisar y confirmar ${icon("arrow")}</button>`
          : '<span class="muted">Confirmación en caja</span>'}
      </div>
      <div class="order-actions">
        ${pedido.fila ? '<small class="muted">El código se usa al cobrar.</small>' :
          `<button type="button" class="soft" data-guardar ${detalle.length ? "" : "disabled"}>Guardar borrador</button>`}
        <button type="button" class="quiet" data-vaciar ${detalle.length ? "" : "disabled"}>${icon("trash")} Vaciar</button>
      </div>
      ${estado.borradores.some((b) => b.punto === estado.punto)
        ? '<button type="button" class="quiet" data-borradores>Borradores del punto</button>' : ""}
    </div>`;
  if (cajero) accesoMenu(panel.querySelector(".order-head"));
  actualizarImportes(panel, detalle);
  panel.querySelector(".order-lines").scrollTop = scroll;
  if (foco) panel.querySelector(`[data-foco="${CSS.escape(foco)}"]`)?.focus();
}

function cambiarCantidad(pedido, linea, valor) {
  if (valor === linea.cantidad) return;
  invalidarPrecio(pedido, linea);
  linea.cantidad = valor;
}

function selectorObservaciones(oferta, nota = "") {
  const opciones = ofertaCompleta(oferta)?.opciones || [];
  const conocidas = new Map(opciones.map((opcion) => [normalizar(opcion), opcion]));
  const partes = nota.split(",").map((parte) => conocidas.get(normalizar(parte.trim())));
  const anterior = nota && !partes.every(Boolean) ? [nota] : [];
  const seleccionadas = new Set(anterior.length ? anterior : partes);
  return `<fieldset class="grupo-eleccion" data-observaciones data-nota-original="${esc(nota)}">
    <legend>Indicaciones para cocina</legend>
    <div class="opciones-tactiles observacion-opciones">${[...opciones, ...anterior].map((texto) => `
      <label class="opcion-tactil"><input type="checkbox" value="${esc(texto)}"
        ${seleccionadas.has(texto) ? "checked" : ""}>${esc(texto)}</label>`).join("")}</div>
  </fieldset>`;
}

function observacionElegida(grupo) {
  const opciones = [...grupo.querySelectorAll('input[type="checkbox"]')];
  if (opciones.every((opcion) => opcion.checked === opcion.defaultChecked)) return grupo.dataset.notaOriginal;
  return opciones.filter((opcion) => opcion.checked).map((opcion) => opcion.value).join(", ");
}

function editarObservacion(panel, pedido, linea) {
  const producto = detalleCarrito(pedido).find((item) => item.oferta === linea.oferta);
  abrirDialogo(`Observaciones de ${producto.nombre}`, `<form class="stack">
    ${selectorObservaciones(linea.oferta, linea.nota)}
    ${errorCampo}<div class="row actions">${cancelar}<button type="submit">Guardar observaciones</button></div>
  </form>`, (dialog) => desdeDialogo(dialog, (form) => {
    const nota = observacionElegida(form.querySelector("[data-observaciones]"));
    if (nota.length > 200) return mostrarError(form, "La observación admite hasta 200 caracteres.");
    linea.nota = nota;
    dialog.close();
    pintarPedido(panel);
  }), "dialogo-observaciones");
}

function editarPreparaciones(panel, pedido, linea) {
  const nombre = detalleCarrito(pedido).find((item) => item.oferta === linea.oferta).nombre;
  const grupos = linea.preparaciones?.length ? linea.preparaciones : [
    { cantidad: 1, observacion: linea.nota },
    { cantidad: linea.cantidad - 1, observacion: linea.nota },
  ];
  const fila = ({ cantidad, observacion }) => `<div class="fields three" data-preparacion>
    <label>Unidades<input name="cantidad" type="number" inputmode="none" min="1" max="999" step="1" value="${cantidad}" required></label>
    <details class="preparacion-notas"><summary>Observaciones <small data-resumen-nota>${esc(observacion)}</small></summary>
      ${selectorObservaciones(linea.oferta, observacion)}</details>
    <div class="row"><button class="quiet" type="button" data-quitar-preparacion>Quitar grupo</button></div>
  </div>`;
  abrirDialogo(`Preparaciones de ${nombre}`, `<form class="paso-layout"><div class="stack paso-principal">
    <div class="stack" data-preparaciones>${grupos.map(fila).join("")}</div>
    <div class="row"><button class="soft" type="button" data-agregar-preparacion>Agregar grupo</button>
      <span data-unidades-preparacion aria-live="polite"></span></div>
    ${errorCampo}</div>${teclado}
    <div class="row actions acciones-paso">${cancelar}<button type="submit">Guardar preparaciones</button></div>
  </form>`, (dialog) => {
    const form = dialog.querySelector("form");
    const lista = form.querySelector("[data-preparaciones]");
    const agregar = form.querySelector("[data-agregar-preparacion]");
    let campoCantidad = lista.querySelector('[name="cantidad"]');
    lista.addEventListener("focusin", (event) => {
      if (event.target.name === "cantidad") campoCantidad = event.target;
    });
    conectarTeclado(dialog, () => campoCantidad.isConnected ? campoCantidad : lista.querySelector('[name="cantidad"]'));
    const actualizar = () => {
      const cantidades = [...lista.querySelectorAll('[name="cantidad"]')];
      const total = sumar(cantidades, (input) => input.valueAsNumber || 0);
      form.querySelector("[data-unidades-preparacion]").textContent = `Total de unidades: ${total}`;
      agregar.disabled = cantidades.length >= 999;
      lista.querySelectorAll("[data-quitar-preparacion]").forEach((control) => { control.disabled = cantidades.length === 1; });
      mostrarError(form, "");
    };
    form.addEventListener("input", (event) => {
      const grupo = event.target.closest("[data-observaciones]");
      if (grupo) grupo.closest("details").querySelector("[data-resumen-nota]").textContent = observacionElegida(grupo);
      actualizar();
    });
    agregar.addEventListener("click", () => {
      lista.insertAdjacentHTML("beforeend", fila({ cantidad: 1, observacion: "" }));
      actualizar();
      lista.lastElementChild.querySelector("summary").focus();
    });
    lista.addEventListener("click", (event) => {
      const quitar = event.target.closest("[data-quitar-preparacion]");
      if (!quitar) return;
      quitar.closest("[data-preparacion]").remove();
      actualizar();
      agregar.focus();
    });
    desdeDialogo(dialog, () => {
      const preparaciones = [...lista.querySelectorAll("[data-preparacion]")].map((grupo) => ({
        cantidad: grupo.querySelector('[name="cantidad"]').valueAsNumber,
        observacion: observacionElegida(grupo.querySelector("[data-observaciones]")),
      }));
      if (preparaciones.some((grupo) => grupo.observacion.length > 200)) {
        return mostrarError(form, "La observación de cada grupo admite hasta 200 caracteres.");
      }
      const total = sumar(preparaciones, (grupo) => grupo.cantidad);
      if (total > 999) return mostrarError(form, "El producto admite hasta 999 unidades.");
      cambiarCantidad(pedido, linea, total);
      linea.nota = preparaciones.length === 1 ? preparaciones[0].observacion : "";
      linea.preparaciones = preparaciones.length > 1 ? preparaciones : [];
      dialog.close();
      pintarPedido(panel);
    });
    actualizar();
  }, "dialogo-numero");
}

function errorPedido(pedido, detalle) {
  if (!detalle.length) return "Agrega al menos un producto.";
  if (detalle.some((linea) => !linea.activo)) return "Quita los productos que ya no están disponibles.";
  if (pedido.modalidad === "mesa") {
    const mesa = buscar(estado.mesas, pedido.mesa);
    if (!mesa?.activo || mesa.punto !== estado.punto || pedidoEnMesa(mesa.id)) return "Selecciona una mesa disponible.";
  }
  if (pedido.operacion === "interno" && !buscar(estado.trabajadores, pedido.trabajador)?.activo) {
    return "Selecciona un trabajador activo.";
  }
  return "";
}

function opcionesTactiles(nombre, titulo, opciones, seleccion = "") {
  return `<fieldset class="grupo-eleccion"><legend>${titulo}</legend><div class="opciones-tactiles">
    ${opciones.map(([valor, etiqueta]) => `<label class="opcion-tactil">
      <input type="radio" name="${nombre}" value="${valor}" ${valor === seleccion ? "checked" : ""} required>
      <span>${etiqueta}</span></label>`).join("")}</div></fieldset>`;
}

function configurarPedido(panel, sincronizar, guardar = false) {
  const pedido = carrito();
  if (pedido.intento) return ofrecerReintento(panel, sincronizar, pedido);
  const detalle = detalleCarrito(pedido);
  if (!detalle.length || detalle.some((linea) => !linea.activo)) {
    return avisar(detalle.length ? "Quita los productos que ya no están disponibles." : "Agrega al menos un producto.");
  }
  if (!guardar && !cajaAbierta()) return avisar("Abre tu caja antes de confirmar.");

  const usaMesas = puntoActual()?.mesas;
  const mesas = estado.mesas.filter((mesa) => mesa.activo && mesa.punto === estado.punto);
  const trabajadores = estado.trabajadores.filter((trabajador) => trabajador.activo);
  const modalidad = pedido.contextoElegido && (usaMesas || pedido.modalidad !== "mesa") ? pedido.modalidad : "";
  const modalidades = [["retiro", "Retiro en barra"]];
  if (usaMesas) modalidades.push(["mesa", "Servicio en mesa"]);
  const operacion = pedido.contextoElegido ? pedido.operacion : "";
  abrirDialogo("Modalidad y operación", `<form class="paso-layout">
    <div class="paso-principal stack">
      ${opcionesTactiles("modalidad", "Modalidad", modalidades, modalidad)}
      <label data-mesas hidden>Mesa<select name="mesa" required>
        ${opcion("", "Selecciona una mesa", pedido.mesa)}
        ${mesas.map((mesa) => {
          const ocupada = Boolean(pedidoEnMesa(mesa.id));
          return opcion(mesa.id, ocupada ? `${mesa.codigo} · Ocupada` : mesa.codigo, pedido.mesa, ocupada);
        }).join("")}</select></label>
      ${pedido.fila ? '<input type="hidden" name="operacion" value="venta"><p>Venta · Pedido de la fila</p>'
        : opcionesTactiles("operacion", "Operación", [["venta", "Venta"], ["interno", "Consumo interno"]], operacion)}
      <label data-trabajadores hidden>Trabajador<select name="trabajador" required>
        ${opcion("", "Selecciona un trabajador", pedido.trabajador)}
        ${opciones(trabajadores, pedido.trabajador)}</select></label>
      ${errorCampo}
    </div>
    <aside class="paso-resumen stack">
      <h3>Tu pedido</h3>
      <ul class="list">${detalle.map((linea) => `<li>${linea.cantidad} × ${esc(linea.nombre)}</li>`).join("")}</ul>
      <strong>${dinero(sumar(detalle, (linea) => linea.subtotal))}</strong>
    </aside>
    <div class="row actions acciones-paso">${cancelar}<button type="submit">${guardar ? "Guardar borrador" : "Continuar"} ${icon("arrow")}</button></div>
  </form>`, (dialog) => {
    const form = dialog.querySelector("form");
    const avanzar = form.querySelector('[type="submit"]');
    const actualizar = () => {
      const mesa = form.elements.modalidad.value === "mesa";
      const interno = form.elements.operacion.value === "interno";
      form.querySelector("[data-mesas]").hidden = !mesa;
      form.elements.mesa.disabled = !mesa;
      form.querySelector("[data-trabajadores]").hidden = !interno;
      form.elements.trabajador.disabled = !interno;
      const elegida = (campo) => campo.value && !campo.selectedOptions[0]?.disabled;
      avanzar.disabled = !form.elements.modalidad.value || !form.elements.operacion.value
        || (mesa && !elegida(form.elements.mesa)) || (interno && !elegida(form.elements.trabajador));
      mostrarError(form, "");
    };
    form.addEventListener("change", actualizar);
    desdeDialogo(dialog, () => accion(avanzar, async () => {
      const { modalidad, operacion, mesa, trabajador } = form.elements;
      pedido.modalidad = modalidad.value;
      pedido.operacion = operacion.value;
      pedido.mesa = mesa.disabled ? "" : mesa.value;
      pedido.trabajador = trabajador.disabled ? "" : trabajador.value;
      pedido.contextoElegido = true;
      if (guardar) {
        await guardarBorrador(panel, sincronizar);
        dialog.close();
      } else {
        await revisar(panel, sincronizar, pedido, form);
      }
    }, form));
    actualizar();
  }, "dialogo-venta");
}

async function revisar(panel, sincronizar, pedido, pasoAnterior) {
  const error = errorPedido(pedido, detalleCarrito(pedido));
  if (error) throw new Error(error);
  const datos = datosPedido(pedido);
  const caja = cajaPropia()?.id;
  if (!caja || !cajaAbierta()) throw new Error("Abre tu caja antes de confirmar.");
  const revision = await operar("revisar", { pedido: datos });
  if (!pasoAnterior.isConnected || !pasoAnterior.closest("dialog").open || !panel.isConnected || carrito() !== pedido) return;
  if (JSON.stringify(datos) !== JSON.stringify(datosPedido(pedido))) throw new Error("El pedido cambió. Vuelve a revisarlo.");

  const total = revision.total_clp;
  const interno = pedido.operacion === "interno";
  const trabajador = buscar(estado.trabajadores, pedido.trabajador)?.nombre;
  const mesa = buscar(estado.mesas, pedido.mesa)?.codigo;
  abrirDialogo("Revisar operación", `<form class="paso-layout">
    <div class="paso-principal stack">
      <div class="revision-total between">
        <div><h3>${interno ? "Consumo interno" : "Total a pagar"}</h3>
          <span>${mesa ? `Mesa ${esc(mesa)}` : "Retiro en barra"}</span></div><strong>${dinero(total)}</strong>
      </div>
      <ul class="list revision-lineas">${revision.lineas.map((linea) => `<li>${linea.cantidad} × ${esc(linea.nombre)} · ${dinero(linea.subtotal_clp)}
        ${linea.preparaciones.length ? `<ul>${linea.preparaciones.map((p) =>
          `<li>${p.cantidad} × ${esc(p.observacion || "Sin observaciones")}</li>`).join("")}</ul>`
          : linea.observacion ? `<small> · ${esc(linea.observacion)}</small>` : ""}</li>`).join("")}</ul>
      ${interno ? `<p>Trabajador: <strong>${esc(trabajador)}</strong>. Sin cobro.</p>` : `
        ${opcionesTactiles("medio", "Medio de pago", [["efectivo", "Efectivo"], ["tarjeta", "Tarjeta"]])}
        <div data-efectivo class="stack" hidden>
          <label class="importe-recibido">Efectivo recibido<input name="recibido" type="number" inputmode="none"
            min="0" max="999999999999" step="1" placeholder="Ingresa el monto" autocomplete="off" required disabled></label>
          <p data-vuelto aria-live="polite"></p>
        </div>`}
      ${errorCampo}
    </div>
    ${interno ? "" : teclado}
    <div class="row actions acciones-paso">
      <button type="button" class="soft" data-regresar>Volver</button>
      <button type="submit">Confirmar operación</button>
    </div>
  </form>`, (dialog) => {
    const form = dialog.querySelector("form");
    const boton = form.querySelector('[type="submit"]');
    const volver = form.querySelector("[data-regresar]");
    const cerrar = dialog.querySelector("[data-cancelar]");
    volver.addEventListener("click", () => configurarPedido(panel, sincronizar));
    const { medio, recibido } = form.elements;
    function actualizarPago() {
      if (interno) return;
      const efectivo = medio.value === "efectivo";
      if (!efectivo) recibido.value = "";
      form.querySelector("[data-efectivo]").hidden = !efectivo;
      form.querySelector("[data-teclado]").hidden = !efectivo;
      recibido.disabled = !efectivo;
      const vuelto = recibido.valueAsNumber - total;
      const suficiente = recibido.value !== "" && recibido.validity.valid && Number.isSafeInteger(vuelto) && vuelto >= 0;
      form.querySelector("[data-vuelto]").textContent = suficiente ? `Vuelto: ${dinero(vuelto)}`
        : recibido.value ? "El efectivo recibido no cubre el total." : "";
      boton.disabled = !medio.value || (efectivo && !suficiente);
    }
    if (!interno) {
      conectarTeclado(dialog, () => recibido);
      form.addEventListener("input", actualizarPago);
      form.addEventListener("change", (event) => {
        if (event.target.name === "medio" && medio.value === "efectivo") recibido.focus();
      });
      actualizarPago();
    }
    desdeDialogo(dialog, () => accion(boton, async () => {
      const pago = interno ? null : { medio: medio.value, recibido: medio.value === "efectivo" ? recibido.valueAsNumber : null };
      pedido.intento = { pedido: datos, caja, revision: revision.firma, clave: crypto.randomUUID(), pago };
      volver.disabled = true;
      cerrar.disabled = true;
      try {
        await confirmar(panel, sincronizar, pedido);
      } finally {
        volver.disabled = false;
        cerrar.disabled = false;
      }
    }, form));
    dialog.oncancel = (event) => {
      if (pedido.intento) event.preventDefault();
    };
  }, "dialogo-venta");
}

async function confirmar(panel, sincronizar, pedido) {
  const intento = pedido.intento;
  let registro;
  try {
    registro = await operar("confirmar", intento);
  } catch (error) {
    if (!(error instanceof ErrorRed)) {
      delete pedido.intento;
      throw error;
    }
    ofrecerReintento(panel, sincronizar, pedido);
    return;
  }
  vaciarCarrito(intento.pedido.punto);
  if (intento.pago?.medio === "efectivo") await simularCajon("Cobro en efectivo registrado.");
  try {
    await sincronizar();
  } catch (error) {
    avisar(`Pedido registrado. Actualización pendiente: ${error.message}`);
  }
  if (panel.isConnected) pintarPedido(panel);
  const comprobante = registro.comprobante;
  abrirDialogo(`Detalle del pedido ${registro.pedido_id}`, `<div class="resultado-venta">
    <div class="stack resultado-operacion">
    <div class="revision-total"><h3>${comprobante ? "Pago confirmado" : "Consumo interno"}</h3>
      <strong>${dinero(registro.total_clp)}</strong>${comprobante ? `<p>${esc(comprobante.medio)}</p>` : ""}</div>
    ${registro.vuelto_clp !== null ? `<p>Vuelto ${dinero(registro.vuelto_clp)}</p>` : ""}
    <div><h3>Folios del pedido</h3><ul class="list">${registro.folios.map((folio) => `<li>${esc(folio)}</li>`).join("")}</ul></div>
    </div>
    ${comprobante ? mostrarComprobante(comprobante) : ""}
    <div class="row actions resultado-acciones"><button type="button" data-cancelar>Nueva venta</button></div>
  </div>`, undefined, comprobante ? "dialogo-comprobante" : "");
}

function mostrarComprobante(comprobante) {
  return `<section class="comprobante-venta" aria-labelledby="titulo-boleta">
    <div class="comprobante-encabezado">
      <strong>Parque Safari</strong>
      <h3 id="titulo-boleta">Comprobante simulado</h3>
      <span>${esc(comprobante.punto)} · ${esc(fechaComprobante.format(new Date(comprobante.fecha)))}</span>
      <span class="comprobante-folio">${esc(comprobante.folio)}</span>
    </div>
    <table aria-label="Productos del comprobante">
      <thead><tr><th scope="col">Cant.</th><th scope="col">Producto</th><th scope="col">Importe</th></tr></thead>
      <tbody>${comprobante.lineas.map((linea) => `<tr><td>${linea.cantidad}</td>
        <td>${esc(linea.nombre)}</td><td>${dinero(linea.importe_clp)}</td></tr>`).join("")}</tbody>
    </table>
    <div class="between comprobante-total"><span>Total pagado</span><strong>${dinero(comprobante.total)}</strong></div>
    <div class="comprobante-seguir">
      <img src="${esc(comprobante.qr)}" alt="Código QR de seguimiento del pedido ${esc(comprobante.numero)}" width="158" height="158">
      <strong>Escanea para seguir tu pedido</strong>
      <a href="${esc(comprobante.enlace)}" target="_blank" rel="noopener noreferrer">Abrir seguimiento</a>
    </div>
  </section>`;
}

function ofrecerReintento(panel, sincronizar, pedido) {
  abrirDialogo("Confirmación pendiente", `<form class="stack">
    <p>El servidor podría haber recibido la operación. Consulta su resultado reenviando la misma solicitud.</p>
    ${errorCampo}<div class="row actions">${cancelar}<button type="submit">Reintentar confirmación</button></div>
    </form>`, (dialog) => desdeDialogo(dialog, (form) => accion(form.querySelector('[type="submit"]'),
      () => confirmar(panel, sincronizar, pedido), form)));
}

function pedirPrecio(panel, pedido, linea, sincronizar) {
  const detalle = detalleCarrito(pedido).find((item) => item.oferta === linea.oferta);
  const solicitud = solicitudDeLinea(pedido, linea);
  if (solicitud) {
    abrirDialogo(solicitud.estado === "aprobado" ? "Precio autorizado" : "Solicitud pendiente",
      `<div class="stack"><p>${esc(detalle.nombre)} · ${linea.cantidad} un. · ${dinero(solicitud.precio)} por unidad</p>
      <p>${esc(solicitud.motivo)}</p><div class="row actions">${cancelar}</div></div>`);
    return;
  }
  abrirDialogo("Solicitar precio especial", `<form class="paso-layout"><div class="stack paso-principal">
    <p><strong>${esc(detalle.nombre)}</strong> · ${linea.cantidad} un. · Precio original ${dinero(detalle.base)}</p>
    <label>Precio solicitado por unidad<input name="precio" type="number" inputmode="none" min="0" max="999999999" step="1" required></label>
    <label>Motivo<textarea name="motivo" maxlength="200" required></textarea></label>
    ${errorCampo}</div>${teclado}<div class="row actions acciones-paso">${cancelar}<button>Enviar solicitud</button></div></form>`, (dialog) => {
    conectarTeclado(dialog, () => dialog.querySelector('[name="precio"]'));
    desdeDialogo(dialog, (form) => accion(form.querySelector("button:not([type])"), async () => {
      const precio = form.elements.precio.valueAsNumber;
      const motivo = form.elements.motivo.value.trim();
      if (!motivo || precio === detalle.base) return mostrarError(form, "Ingresa un precio distinto y un motivo.");
      const resultado = await operar("precio", { pedido: datosPedido(pedido), oferta: linea.oferta,
        cantidad: linea.cantidad, precio, motivo });
      pedido.id = resultado.borrador;
      dialog.close();
      await sincronizar();
      pintarPedido(panel);
      avisar("Solicitud pendiente de autorización. El pedido quedó guardado como borrador.");
    }, form));
  }, "dialogo-numero");
}

async function guardarBorrador(panel, sincronizar) {
  const pedido = carrito();
  if (!pedido.lineas.length) return;
  const punto = estado.punto;
  await operar("borrador", { pedido: datosPedido(pedido) });
  vaciarCarrito(punto);
  await sincronizar();
  pintarPedido(panel);
  avisar("Borrador disponible para continuar en este punto.");
}

function abrirBorradores(panel) {
  const borradores = estado.borradores.filter((b) => b.punto === estado.punto);
  abrirDialogo("Borradores del punto", `<div class="stack">${borradores.map((b) =>
    `<button class="soft" data-borrador="${esc(b.pedido.id)}">Retomar de ${esc(b.responsable)} · ${b.pedido.lineas.length} ${b.pedido.lineas.length === 1 ? "producto" : "productos"}</button>`).join("")}</div>`, (dialog) => {
    dialog.querySelectorAll("[data-borrador]").forEach((button) => button.addEventListener("click", () => {
      const registro = borradores.find((b) => b.pedido.id === button.dataset.borrador);
      const cargar = () => {
        vaciarCarrito();
        estado.carritos[estado.punto] = { ...structuredClone(registro.pedido), contextoElegido: true };
        pintarPedido(panel);
      };
      if (carrito().lineas.length) confirmarAccion("Retomar borrador", "El pedido abierto se reemplazará por el borrador.", "Retomar", cargar);
      else {
        dialog.close();
        cargar();
      }
    }));
  });
}

function conectarPedido(panel, sincronizar) {
  panel.addEventListener("click", (event) => {
    const control = event.target.closest("button");
    if (!control || !panel.contains(control)) return;
    const pedido = carrito();
    const fila = control.closest("[data-linea]");
    const linea = pedido.lineas.find((item) => item.oferta === fila?.dataset.linea);
    if (control.hasAttribute("data-revisar")) {
      configurarPedido(panel, sincronizar);
      return;
    }
    if (pedido.intento) return avisar("Resuelve la confirmación pendiente antes de modificar el pedido.");
    if (control.hasAttribute("data-cargar-fila")) return cargarFila(panel, sincronizar, pintarPedido);
    if (control.hasAttribute("data-guardar")) configurarPedido(panel, sincronizar, true);
    if (control.hasAttribute("data-borradores")) abrirBorradores(panel);
    if (control.hasAttribute("data-vaciar")) {
      confirmarAccion("Vaciar pedido", "Se quitarán los productos del pedido abierto.", "Vaciar", () => {
        vaciarCarrito();
        pintarPedido(panel);
      });
    }
    if (!linea) return;
    if (control.hasAttribute("data-quitar")) {
      invalidarPrecio(pedido, linea);
      pedido.lineas = pedido.lineas.filter((item) => item !== linea);
      if (!pedido.lineas.length && pedido.fila) vaciarCarrito();
      pintarPedido(panel);
      panel.querySelector(".remove, [data-revisar]:enabled")?.focus();
    }
    if (control.hasAttribute("data-precio")) pedirPrecio(panel, pedido, linea, sincronizar);
    if (control.hasAttribute("data-editar-nota")) editarObservacion(panel, pedido, linea);
    if (control.hasAttribute("data-separar")) editarPreparaciones(panel, pedido, linea);
    if (control.hasAttribute("data-numero")) {
      const producto = detalleCarrito(pedido).find((item) => item.oferta === linea.oferta);
      abrirNumero(`Cantidad de ${producto.nombre}`, { min: 1, max: 999, value: linea.cantidad }, (cantidad) => {
        cambiarCantidad(pedido, linea, cantidad);
        pintarPedido(panel);
      });
    }
    if (control.dataset.cantidad) {
      const valor = Math.max(1, Math.min(999, linea.cantidad + Number(control.dataset.cantidad)));
      cambiarCantidad(pedido, linea, valor);
      pintarPedido(panel);
    }
  });
}

export function venta(root, sincronizar) {
  root.innerHTML = titulo("Nueva venta") + `<div class="sale-layout">
    <section class="catalogo" aria-labelledby="titulo-catalogo">
      <div class="catalog-toolbar between"><h2 id="titulo-catalogo">Elige tus productos</h2>
        <div class="catalog-tools">
          <button class="quiet icon-only" type="button" aria-label="Buscar productos" data-toggle="busqueda" aria-controls="buscar" aria-expanded="false">${icon("search")}</button>
          <button class="quiet" type="button" data-toggle="filtros" aria-controls="filtrar" aria-expanded="false">${icon("filter")} <span data-orden-actual></span></button>
        </div>
        <div id="buscar" class="catalog-popover panel" hidden><label>Buscar productos<input data-buscar type="search"
          value="${esc(estado.catalogo.busqueda)}" placeholder="Nombre del producto"></label></div>
        <div id="filtrar" class="catalog-popover panel stack" hidden>
          <label>Ordenar por<select data-filtro="orden">${Object.entries(ordenes).map(([key, label]) => opcion(key, label, estado.catalogo.orden)).join("")}</select></label>
          <label>Categoría<select data-filtro="categoria">${Object.entries(categorias).map(([key, label]) => opcion(key, label, estado.catalogo.categoria)).join("")}</select></label>
          <button type="button" class="soft" data-limpiar>Limpiar filtros</button>
        </div>
      </div>
      <div class="catalog-grid"></div>
      <button type="button" class="soft mobile-order" data-ir-pedido>Ver pedido ${icon("arrow")}</button>
    </section>
    <aside class="panel order" tabindex="-1" aria-labelledby="titulo-pedido"></aside>
  </div>`;
  const panel = root.querySelector(".order");
  const grid = root.querySelector(".catalog-grid");
  const toolbar = root.querySelector(".catalog-toolbar");
  const buscarInput = root.querySelector("[data-buscar]");
  const popovers = { busqueda: root.querySelector("#buscar"), filtros: root.querySelector("#filtrar") };

  function pintarCatalogo() {
    const ofertas = productosFiltrados();
    grid.innerHTML = ofertas.length ? ofertas.map(tarjeta).join("") : `<div class="panel stack">
      ${vacio("No hay productos para esta búsqueda.")}<button type="button" class="soft" data-limpiar>Limpiar filtros</button></div>`;
    toolbar.querySelector("[data-orden-actual]").textContent = ordenes[estado.catalogo.orden];
  }

  function mostrarPopover(nombre = "") {
    for (const [clave, popover] of Object.entries(popovers)) {
      popover.hidden = clave !== nombre;
      toolbar.querySelector(`[data-toggle="${clave}"]`).setAttribute("aria-expanded", String(clave === nombre));
    }
  }

  pintarCatalogo();
  pintarPedido(panel);
  conectarPedido(panel, sincronizar);
  const layout = root.querySelector(".sale-layout");
  layout.addEventListener("click", (event) => {
    const control = event.target.closest("button");
    if (!toolbar.contains(event.target)) mostrarPopover();
    if (!control) return;
    const nombre = control.dataset.toggle;
    if (nombre) {
      const abrir = popovers[nombre].hidden;
      mostrarPopover(abrir ? nombre : "");
      if (abrir && nombre === "busqueda") buscarInput.focus();
    }
    if (control.hasAttribute("data-limpiar")) {
      estado.catalogo = { busqueda: "", categoria: "", orden: "popular" };
      buscarInput.value = "";
      toolbar.querySelector('[data-filtro="orden"]').value = "popular";
      toolbar.querySelector('[data-filtro="categoria"]').value = "";
      pintarCatalogo();
      mostrarPopover();
      toolbar.querySelector('[data-toggle="filtros"]').focus();
    }
    if (control.dataset.producto) {
      const pedido = carrito();
      if (pedido.intento) return avisar("Resuelve la confirmación pendiente antes de modificar el pedido.");
      const linea = pedido.lineas.find((item) => item.oferta === control.dataset.producto);
      if (linea?.cantidad === 999) return avisar("Máximo 999 unidades por producto.");
      if (linea) {
        cambiarCantidad(pedido, linea, linea.cantidad + 1);
        if (linea.preparaciones?.length) {
          const grupo = linea.preparaciones.find((p) => !p.observacion);
          if (grupo) grupo.cantidad += 1;
          else linea.preparaciones.push({ cantidad: 1, observacion: "" });
        }
      } else pedido.lineas.push({ oferta: control.dataset.producto, cantidad: 1, nota: "" });
      pintarPedido(panel);
      avisar(`${control.querySelector(".product-name").textContent} agregado al pedido.`);
    }
    if (control.hasAttribute("data-ir-pedido")) {
      panel.scrollIntoView({ block: "start" });
      panel.focus({ preventScroll: true });
    }
  });
  toolbar.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    toolbar.querySelector('[aria-expanded="true"]')?.focus();
    mostrarPopover();
  });
  buscarInput.addEventListener("input", () => {
    estado.catalogo.busqueda = buscarInput.value;
    pintarCatalogo();
  });
  toolbar.addEventListener("change", (event) => {
    const filtro = event.target.dataset.filtro;
    if (filtro) {
      estado.catalogo[filtro] = event.target.value;
      pintarCatalogo();
    }
  });
}
