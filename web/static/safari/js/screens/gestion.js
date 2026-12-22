import { accion, operar } from "../api.js";
import { diaChile, roles } from "../dominio.js";
import { buscar, estado, usuarioActual } from "../estado.js";
import { avisar, dinero, errorCampo, esc, metrica, opcion, opciones, tabla, titulo, vacio } from "../ui.js";

const mesActual = diaChile().slice(0, 7);
const filtroReporte = { inicio: `${mesActual}-01`, fin: diaChile(), punto: "" };
const minutos = new Intl.NumberFormat("es-CL", { maximumFractionDigits: 1 });
const unidades = new Intl.NumberFormat("es-CL", { maximumFractionDigits: 0 });

function graficoProductos(productos) {
  const visibles = productos.slice(0, 10);
  const maximo = Math.max(1, ...visibles.map((p) => p.cantidad));
  return `<figure class="ranking-grafico">
    <figcaption class="muted">
      Unidades vendidas · escala de 0 a ${unidades.format(maximo)}
      ${productos.length > visibles.length ? ` · Primeros ${visibles.length} de ${productos.length}` : ""}
    </figcaption>
    <ol class="ranking-barras" role="list">
      ${visibles.map((p) => `<li>
        <div class="ranking-etiqueta">
          <span>${esc(p.nombre)}</span><strong>${unidades.format(p.cantidad)}</strong>
        </div>
        <meter min="0" max="${maximo}" value="${Number(p.cantidad)}" aria-hidden="true"></meter>
      </li>`).join("")}
    </ol>
  </figure>`;
}

function pintarReporte(panel, informe) {
  const promedio = informe.promedio_entrega_segundos === null ? "—" :
    `${minutos.format(informe.promedio_entrega_segundos / 60)} min`;
  const { productos, trabajadores } = informe;
  panel.innerHTML = `<article class="panel stack"><div class="between"><h2>Operaciones del período</h2><small class="muted">
    ${informe.ventas_anuladas} anuladas</small></div>
    <div class="metrics">${metrica("Importe de ventas", dinero(informe.ventas_clp))}
      ${metrica("Ventas", informe.cantidad_ventas)}${metrica("Importe de consumo interno", dinero(informe.consumo_clp))}
      ${metrica("Consumos", informe.cantidad_consumos)}</div></article>
    <article class="panel stack"><h2>Tiempos de entrega</h2>
    <div class="metrics">${metrica("Promedio de entrega completa", promedio)}
      ${metrica("Pedidos completos", informe.pedidos_completos)}${metrica("Pedidos pendientes", informe.pedidos_pendientes)}</div>
    <small class="muted">Desde la confirmación hasta la entrega del último producto.</small></article>
    <div class="two-panels reporte-detalle">
      <article class="panel stack"><h2>Productos más vendidos</h2>${productos.length
        ? graficoProductos(productos) +
          tabla(["Producto", "Unidades"], productos.map((p) => [esc(p.nombre), p.cantidad]), "Ranking de productos")
        : vacio("No hay ventas en este período.")}</article>
      <article class="panel stack"><h2>Consumo interno por trabajador</h2>${trabajadores.length
        ? tabla(["Trabajador", "Productos consumidos", "Total"], trabajadores.map((t) => [
          esc(t.nombre),
          t.productos.length ? `<details><summary>Ver detalle (${t.productos.length})</summary>
            <ul class="list">${t.productos.map((p) =>
              `<li>${p.cantidad} × ${esc(p.nombre)} · ${dinero(p.importe_clp)}</li>`).join("")}</ul></details>` : "—",
          dinero(t.cantidad),
        ]), "Consumos por trabajador")
        : vacio("No hay consumos en este período.")}</article>
    </div>`;
}

export function reportes(root) {
  root.innerHTML = titulo("Reportes", "Ventas, consumos internos y entregas por período.") + `
    <section class="workspace">
      <form class="panel stack" data-reporte><div class="fields three">
        <label>Fecha inicial<input type="date" name="inicio" value="${filtroReporte.inicio}" required></label>
        <label>Fecha final<input type="date" name="fin" value="${filtroReporte.fin}" required></label>
        <label>Punto de atención<select name="punto">${opcion("", "Todos los puntos", filtroReporte.punto)}
          ${opciones(estado.puntos, filtroReporte.punto)}</select></label></div>
        ${errorCampo}<div><button>Aplicar filtros</button></div>
      </form><div class="stack" data-resultados></div>
    </section>`;
  const panel = root.querySelector("[data-resultados]");
  const form = root.querySelector("[data-reporte]");
  const control = form.querySelector("button");
  function consultar(filtros) {
    return accion(control, async () => {
      panel.innerHTML = '<p class="panel" role="status">Consultando operaciones…</p>';
      try {
        const informe = await operar("reportar", filtros);
        Object.assign(filtroReporte, filtros);
        pintarReporte(panel, informe);
      } catch (error) {
        panel.replaceChildren();
        throw error;
      }
    }, form);
  }
  consultar(filtroReporte);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    consultar(Object.fromEntries(new FormData(form)));
  });
}

export function perfil(root, sincronizar) {
  const usuario = usuarioActual();
  const editable = usuario.rol !== "chef";
  const puntos = usuario.rol === "admin" ? "Gestión global" :
    usuario.puntos.map((id) => buscar(estado.puntos, id)?.nombre).filter(Boolean).join(", ");
  root.innerHTML = titulo("Mi perfil") + `<section class="workspace"><form class="panel stack" data-perfil>
    <h2>Datos de mi cuenta</h2>
    <div class="fields"><label>Nombre<input name="nombre" value="${esc(usuario.nombre)}" maxlength="90" ${editable ? "required" : "readonly"}></label>
      <label>Usuario<input value="${esc(usuario.cuenta)}" readonly></label>
      <label>Perfil<input value="${esc(roles[usuario.rol])}" readonly></label>
      <label>Puntos asignados<input value="${esc(puntos)}" readonly></label></div>
    ${errorCampo}<div class="between">${editable ? "<button>Guardar perfil</button>" : ""}
      <button class="soft" type="submit" form="salir">Cerrar sesión</button></div></form></section>`;
  root.querySelector("[data-perfil]").addEventListener("submit", (event) => {
    event.preventDefault();
    if (!editable) return;
    const form = event.currentTarget;
    accion(form.querySelector("button"), async () => {
      const perfil = await operar("perfil", { nombre: form.elements.nombre.value });
      form.elements.nombre.value = perfil.nombre;
      await sincronizar();
      avisar("Nombre actualizado.");
    }, form);
  });
}
