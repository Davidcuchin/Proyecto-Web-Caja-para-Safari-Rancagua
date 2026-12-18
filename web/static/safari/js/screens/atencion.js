import { accion, ErrorRed, operar } from "../api.js";
import { botonNumerico, vincularCamposNumericos } from "../teclado.js";
import { destino } from "../dominio.js";
import {
  buscar, estado, pedidoEnMesa, pedidosDelPunto, puntoActual, saldo,
} from "../estado.js";
import {
  abrirDialogo, avisar, cancelar, confirmarAccion, desdeDialogo, dinero, errorCampo, esc,
  eventoClick, hora, insignia, opcion, opciones, tabla, titulo, vacio,
} from "../ui.js";

const pendientes = (pedido) => pedido.pendiente ?? pedido.lineas.some((linea) => saldo(linea) > 0);
const modalidad = (pedido) => {
  if (pedido.modalidad !== "mesa") return "Retiro en barra";
  const codigo = buscar(estado.mesas, pedido.mesa || pedido.ultimaMesa)?.codigo;
  return codigo ? `Mesa ${codigo}` : "Servicio en mesa";
};

function duracion(desde, hasta) {
  const minutos = Math.max(0, Math.floor((hasta - desde) / 60000));
  if (!minutos) return "Menos de 1 min";
  const horas = Math.floor(minutos / 60);
  return horas ? `${horas} h ${minutos % 60} min` : `${minutos} min`;
}

export function actualizarTiempoMesas(root) {
  root.querySelectorAll("[data-ocupada-desde]").forEach((celda) => {
    celda.textContent = duracion(Number(celda.dataset.ocupadaDesde), Date.now());
  });
}

export function mesas(root, sincronizar) {
  const punto = puntoActual();
  const registros = estado.mesas.filter((mesa) => mesa.punto === estado.punto && mesa.activo);
  const disponibles = registros.filter((mesa) => !pedidoEnMesa(mesa.id));
  const filas = registros.map((mesa) => {
    const pedido = pedidoEnMesa(mesa.id);
    const acciones = pedido ? `<div class="row">
      <button class="soft" type="button" data-trasladar="${pedido.id}" data-foco="trasladar-${pedido.id}" ${disponibles.length ? "" : "disabled"}>Trasladar</button>
      <button class="soft" type="button" data-liberar="${pedido.id}" data-foco="liberar-${pedido.id}" ${pendientes(pedido) ? "disabled" : ""}>Liberar</button>
      ${pendientes(pedido) ? '<small class="muted">Entregas pendientes</small>' : ""}</div>` : "Asignable desde venta";
    let tiempo = "—";
    if (pedido && mesa.desde) {
      tiempo = `<span data-ocupada-desde="${esc(mesa.desde)}">${duracion(mesa.desde, Date.now())}</span>`;
    } else if (mesa.desde && mesa.hasta) {
      tiempo = `<small>Última: ${duracion(mesa.desde, mesa.hasta)}</small>`;
    }
    return [esc(mesa.codigo), insignia(pedido ? "Ocupada" : "Disponible", Boolean(pedido)), pedido ? `#${pedido.id}` : "—", tiempo, acciones];
  });
  root.innerHTML = titulo("Mesas del punto") + `<section class="workspace">
    <div class="panel">${!punto?.mesas ? vacio("Este punto funciona con retiro en barra.") : filas.length
      ? tabla(["Mesa", "Estado", "Pedido", "Tiempo de ocupación", "Acciones"], filas, "Mesas del punto")
      : vacio("Todavía no hay mesas habilitadas en este punto.")}</div></section>`;

  const panel = root.querySelector(".workspace");
  eventoClick(panel, "[data-trasladar]", (button) => {
    const pedido = buscar(estado.pedidos, Number(button.dataset.trasladar));
    abrirDialogo(`Trasladar pedido ${pedido.id}`, `<form class="stack">
      <label>Mesa de destino<select name="mesa" required>${opcion("", "Seleccione destino")}${opciones(disponibles, "", "codigo")}</select></label>
      ${errorCampo}<div class="row actions">${cancelar}<button>Confirmar traslado</button></div>
    </form>`, (dialog) => desdeDialogo(dialog, (form) => accion(form.querySelector("button:not([type])"), async () => {
      await operar("trasladar", { pedido: pedido.id, mesa: form.elements.mesa.value });
      dialog.close();
      if (await sincronizar()) mesas(root, sincronizar);
      avisar("Mesa actualizada.");
    }, form)));
  });
  eventoClick(panel, "[data-liberar]", (button) => {
    const pedido = buscar(estado.pedidos, Number(button.dataset.liberar));
    confirmarAccion("Liberar mesa", "Confirma que el cliente se retiró de la mesa.", "Liberar mesa", () =>
      accion(button, async () => {
        await operar("liberar", { pedido: pedido.id });
        if (await sincronizar()) mesas(root, sincronizar);
        avisar("Mesa disponible.");
      }));
  });
}

function cola(root, pedidos, enCurso, mostrar, sinPendientes, tituloHistorial) {
  const abiertos = pedidos.filter(enCurso);
  const historial = pedidos.filter((pedido) => !enCurso(pedido));
  const verHistorial = root.querySelector("[data-historial]")?.open;
  return `${abiertos.length ? abiertos.map(mostrar).join("") : `<div class="panel">${vacio(sinPendientes)}</div>`}
    ${historial.length ? `<details class="panel" data-historial ${verHistorial ? "open" : ""}>
      <summary data-foco="historial">${tituloHistorial} (${historial.length})</summary>
      <div class="stack historial">${historial.map(mostrar).join("")}</div></details>` : ""}`;
}

export function cocina(root, sincronizar) {
  const pedidos = pedidosDelPunto().filter((pedido) => pedido.lineas.some((linea) => linea.tipo === "elaborado"));
  const comanda = (pedido) => `<article class="panel stack">
      <div class="between"><div><h2>Pedido ${pedido.id}</h2><small class="muted">${hora(pedido.confirmado)} · ${esc(modalidad(pedido))}</small></div>
      ${insignia(pedido.listo ? "Listo" : "Pendiente", !pedido.listo)}</div>
      ${tabla(["Producto", "Cantidad", "Observación"], pedido.lineas.filter((linea) => linea.tipo === "elaborado")
        .map((linea) => [esc(linea.nombre), linea.cantidad, `<p>${esc(linea.nota || "—")}</p>`]), `Comanda ${pedido.id}`)}
      ${pedido.listo ? "" : `<div><button type="button" data-listo="${pedido.id}" data-foco="listo-${pedido.id}">Marcar listo</button></div>`}
    </article>`;
  root.innerHTML = titulo("Cocina", "Comandas de preparación del punto de atención.") + `<section class="workspace">
    ${cola(root, pedidos, (pedido) => !pedido.listo, comanda, "No hay comandas pendientes.", "Comandas listas recientes")}
    </section>`;
  eventoClick(root.querySelector(".workspace"), "[data-listo]", (button) => {
    const pedido = buscar(estado.pedidos, Number(button.dataset.listo));
    accion(button, async () => {
      try {
        const comanda = await operar("preparar", { folio: pedido.folioCocina });
        pedido.listo = comanda.listo;
      } catch (error) {
        if (!(error instanceof ErrorRed)) throw error;
        const actualizado = await Promise.resolve(sincronizar()).catch(() => false);
        if (!actualizado || !buscar(estado.pedidos, pedido.id)?.listo) throw error;
      }
      if (!root.contains(button)) return;
      cocina(root, sincronizar);
      avisar("Comanda lista.");
    });
  });
}

export async function verComprobante(pedido) {
  const folio = pedido.folios?.find((folio) => folio.endsWith("-COMPROBANTE")) || `${pedido.id}-COMPROBANTE`;
  const ticket = await operar("comprobante", { folio });
  const lineas = ticket.lineas.map((linea) => `${linea.cantidad} × ${linea.nombre} · ${dinero(linea.importe_clp)}`);
  abrirDialogo("Comprobante interno", `<div class="stack">
    <p><strong>${folio}</strong> · ${esc(buscar(estado.puntos, pedido.punto)?.nombre)}</p>
    <ul class="list">${lineas.map((linea) => `<li>${esc(linea)}</li>`).join("")}</ul>
    <strong>Total ${dinero(ticket.total_clp)}</strong>
    <p class="muted">Copia de un comprobante interno de operación.</p>
    <div class="row actions">${cancelar}<button type="button" data-copiar>Copiar detalle</button></div>
    <div data-texto hidden><label>Detalle para copiar<textarea readonly>${esc([folio, ...lineas, `Total ${dinero(ticket.total_clp)}`].join("\n"))}</textarea></label></div>
    <p data-copia role="status" hidden></p>
  </div>`, (dialog) => dialog.querySelector("[data-copiar]").addEventListener("click", async () => {
    const texto = dialog.querySelector("textarea");
    try {
      await navigator.clipboard.writeText(texto.value);
      const estadoCopia = dialog.querySelector("[data-copia]");
      estadoCopia.hidden = false;
      estadoCopia.textContent = "Detalle copiado.";
    } catch {
      dialog.querySelector("[data-texto]").hidden = false;
      texto.focus();
      texto.select();
    }
  }));
}

function solicitarAnulacion(pedido, root, sincronizar) {
  abrirDialogo(`Solicitar anulación · Pedido ${pedido.id}`, `<form class="stack">
    <label>Motivo<textarea name="motivo" maxlength="200" required></textarea></label>
    ${errorCampo}<div class="row actions">${cancelar}<button>Enviar solicitud</button></div></form>`, (dialog) => {
    desdeDialogo(dialog, (form) => accion(form.querySelector("button:not([type])"), async () => {
      await operar("solicitar-anulacion", { pedido: pedido.id, motivo: form.elements.motivo.value });
      dialog.close();
      if (await sincronizar()) entregas(root, sincronizar);
      avisar("Anulación pendiente de autorización.");
    }, form));
  });
}

export function entregas(root, sincronizar) {
  const pedidos = pedidosDelPunto();
  const cantidades = new Map([...root.querySelectorAll("[data-entrega]")].flatMap((form) => {
    const input = form.elements.cantidad;
    return input.value !== input.defaultValue ? [[form.dataset.linea, input.value]] : [];
  }));
  const entregaPedido = (pedido) => {
      const anulacion = estado.anulaciones.findLast((item) => item.pedido === pedido.id);
      const filas = pedido.lineas.map((linea) => {
        const quedan = saldo(linea);
        const preparaciones = linea.preparaciones?.length
          ? `<ul class="list">${linea.preparaciones.map((p) =>
            `<li>${p.cantidad} × ${esc(p.observacion || "Sin observaciones")}</li>`).join("")}</ul>`
          : linea.nota ? `<small> · ${esc(linea.nota)}</small>` : "";
        return [esc(linea.nombre) + preparaciones, destino(linea.tipo), quedan, `<form class="row" data-entrega="${pedido.id}" data-linea="${esc(linea.id)}">
          <div class="campo-numerico"><input name="cantidad" aria-label="Cantidad a entregar de ${esc(linea.nombre)}, pedido ${pedido.id}" type="number" inputmode="none"
          min="1" max="${quedan}" step="1" value="${quedan ? 1 : 0}" required ${quedan ? "" : "disabled"}>
          ${quedan ? botonNumerico(`cantidad de ${linea.nombre}`) : ""}</div>
          <button data-foco="entregar-${esc(linea.id)}" ${quedan ? "" : "disabled"}>Entregar</button></form>`];
      });
      return `<article class="panel stack">
        <div class="between"><h2>Pedido ${pedido.id}</h2><div class="row">${insignia(modalidad(pedido))}
        ${insignia(pendientes(pedido) ? "Entrega pendiente" : "Entrega completa", pendientes(pedido))}</div></div>
        ${tabla(["Producto", "Destino", "Pendiente", "Entregar ahora"], filas, `Entregas del pedido ${pedido.id}`)}
        <small class="muted">Folios: ${pedido.folios.map(esc).join(" · ")}</small>
        <div class="row"><button class="soft" type="button" data-comprobante="${pedido.id}" data-foco="comprobante-${pedido.id}">Consultar comprobante</button>
        <button class="quiet" type="button" data-anular="${pedido.id}" data-foco="anular-${pedido.id}" ${anulacion?.estado === "pendiente" ? "disabled" : ""}>
          ${anulacion?.estado === "pendiente" ? "Anulación solicitada" : "Solicitar anulación"}</button></div></article>`;
  };
  root.innerHTML = titulo("Barra y entregas", "Registra las unidades efectivamente entregadas.") + `<section class="workspace">
    ${cola(root, pedidos, pendientes, entregaPedido, "No hay entregas pendientes.", "Entregas completas recientes")}
    </section>`;

  const workspace = root.querySelector(".workspace");
  vincularCamposNumericos(workspace);
  for (const form of workspace.querySelectorAll("[data-entrega]")) {
    const cantidad = cantidades.get(form.dataset.linea);
    const input = form.elements.cantidad;
    if (cantidad === undefined || input.disabled) continue;
    input.value = cantidad;
    if (!input.validity.valid) input.value = input.defaultValue;
  }
  workspace.addEventListener("submit", (event) => {
    event.preventDefault();
    const form = event.target;
    const pedido = buscar(estado.pedidos, Number(form.dataset.entrega));
    const linea = buscar(pedido.lineas, form.dataset.linea);
    const cantidad = form.elements.cantidad.valueAsNumber;
    accion(form.querySelector("button:not([type])"), async () => {
      const entrega = await operar("entregar", { linea: linea.id, cantidad });
      form.reset();
      if (await sincronizar()) entregas(root, sincronizar);
      avisar(`Pedido ${pedido.id} · ${entrega.pendiente} unidades pendientes de ${linea.nombre}.`);
    });
  });
  eventoClick(workspace, "[data-comprobante]", (button) => accion(button, () => verComprobante(buscar(estado.pedidos, Number(button.dataset.comprobante)))));
  eventoClick(workspace, "[data-anular]", (button) => solicitarAnulacion(buscar(estado.pedidos, Number(button.dataset.anular)), root, sincronizar));
}
