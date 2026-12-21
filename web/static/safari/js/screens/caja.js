import { accesoMenu } from "../fila.js";
import { accion, operar } from "../api.js";
import { simularCajon } from "../cajon.js";
import { cajaPropia, estado } from "../estado.js";
import { avisar, confirmarAccion, dinero, errorCampo, esc, fecha, insignia, metrica, mostrarError, titulo } from "../ui.js";
import { botonNumerico, vincularCamposNumericos } from "../teclado.js";

export function caja(root, sincronizar) {
  const turno = estado.jornada;
  const propia = cajaPropia();
  const abierta = propia?.abierta && turno.abierta;
  const otraCaja = estado.cajas.some((item) => item.abierta && item.usuario === estado.usuario && item.punto !== estado.punto);
  const abiertas = estado.cajasAbiertas;
  const esperado = propia?.esperado ?? 0;
  const puedeAbrir = turno.abierta && !otraCaja && !propia?.cerradaEnJornada;

  const compartida = Boolean(document.querySelector("#bloquear-terminal"));
  root.innerHTML = titulo("Jornada y caja", compartida
    ? "Control del fondo, las ventas y el arqueo de la caja del punto."
    : "Control del fondo, las ventas y el arqueo de la caja individual.") +
    `<section class="workspace"><article class="panel stack">
      <div class="between"><div><h2>Jornada común</h2><p class="muted">${fecha(turno.fecha)}</p></div>
        ${insignia(turno.abierta ? "Abierta" : turno.cerradaHoy ? "Cerrada" : "Sin abrir", !turno.abierta)}</div>
      <div class="row">${turno.abierta
        ? `<button class="soft" type="button" data-cerrar-jornada ${abiertas ? "disabled" : ""}>Cerrar jornada</button>
          <small class="muted">${abiertas} ${abiertas === 1 ? "caja abierta" : "cajas abiertas"}</small>`
        : `<button type="button" data-abrir-jornada ${turno.puedeIniciar ? "" : "disabled"}>${turno.cerradaHoy && turno.puedeIniciar ? "Abrir nueva jornada común" : "Abrir jornada común"}</button>`}</div>
      ${turno.cerradaHoy && turno.puedeIniciar ? '<p class="muted">El cierre anterior se conserva. La próxima jornada tendrá su propio fondo y arqueo.</p>' : turno.cerradaHoy ? '<p class="muted">La jornada de hoy ya finalizó.</p>' : ""}
    </article>
    <article class="panel stack"><div class="between"><h2>${compartida ? "Caja del punto" : "Mi caja"}</h2>${insignia(abierta ? "Abierta" : "Cerrada", !abierta)}</div>
      <div class="metrics">${metrica("Fondo inicial", dinero(propia?.fondo ?? 0))}${metrica("Ventas en efectivo", dinero(propia?.efectivo ?? 0))}
        ${metrica("Tarjeta", dinero(propia?.tarjeta ?? 0))}${metrica("Consumo interno", dinero(propia?.interno ?? 0))}</div>
      ${abierta ? `<form class="stack" data-arqueo>
        <p>Efectivo esperado, incluido el fondo <strong>${dinero(esperado)}</strong></p>
        <div class="fields"><div class="campo-numerico"><label>Efectivo contado<input type="number" name="contado" inputmode="none" min="0" max="999999999999" step="1" required></label>${botonNumerico("efectivo contado")}</div>
        <label>Motivo de diferencia<input name="motivo" maxlength="200" placeholder="Requerido si existe una diferencia"></label></div>
        <p data-diferencia aria-live="polite">Ingresa el efectivo contado.</p>${errorCampo}
        <div><button>Cerrar mi caja</button></div>
      </form>` : `<form class="stack" data-fondo>
        ${propia?.contado != null ? `<p>Efectivo contado en el último cierre <strong>${dinero(propia.contado)}</strong>. Diferencia ${dinero(propia.diferencia)}.${propia.motivo ? ` ${esc(propia.motivo)}` : ""}</p>` : ""}
        <div class="campo-numerico"><label>Fondo inicial verificado<input type="number" name="fondo" inputmode="none" min="0" max="999999999" step="1" required ${puedeAbrir ? "" : "disabled"}></label>
          ${puedeAbrir ? botonNumerico("fondo inicial") : ""}</div>
        ${otraCaja ? '<p class="muted">Tienes una caja abierta en otro punto.</p>' : ""}
        ${propia?.cerradaEnJornada ? '<p class="muted">Tu caja ya se cerró para esta jornada.</p>' : ""}
        ${errorCampo}<div><button ${puedeAbrir ? "" : "disabled"}>Abrir mi caja</button></div>
      </form>`}
    </article></section>`;
  accesoMenu(root.querySelector(".page-heading"));
  vincularCamposNumericos(root);

  async function actualizar(nombre, datos, mensaje) {
    await operar(nombre, datos);
    if (nombre === "abrir-caja") await simularCajon("Fondo inicial registrado.");
    if (await sincronizar()) caja(root, sincronizar);
    avisar(mensaje);
  }

  root.querySelector("[data-abrir-jornada]")?.addEventListener("click", (event) =>
    accion(event.currentTarget, () => actualizar("abrir-jornada", {}, "Jornada abierta.")));
  root.querySelector("[data-cerrar-jornada]")?.addEventListener("click", (event) => {
    const control = event.currentTarget;
    confirmarAccion("Cerrar jornada", "Confirma el cierre de la jornada común.", "Cerrar jornada",
      () => accion(control, () => actualizar("cerrar-jornada", { jornada: turno.id }, "Jornada cerrada.")));
  });
  root.querySelector("[data-fondo]")?.addEventListener("submit", (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    accion(form.querySelector("button:not([type])"), () => actualizar("abrir-caja",
      { punto: estado.punto, jornada: turno.id, fondo: form.elements.fondo.valueAsNumber }, "Caja abierta."), form);
  });
  const arqueo = root.querySelector("[data-arqueo]");
  if (!arqueo) return;
  const { contado, motivo } = arqueo.elements;
  contado.addEventListener("input", () => {
    const diferencia = contado.valueAsNumber - esperado;
    arqueo.querySelector("[data-diferencia]").textContent = Number.isInteger(diferencia)
      ? `Diferencia ${dinero(diferencia)}` : "Ingresa el efectivo contado.";
    if (motivo.value.trim() || diferencia === 0) mostrarError(arqueo, "");
  });
  arqueo.addEventListener("submit", (event) => {
    event.preventDefault();
    const diferencia = contado.valueAsNumber - esperado;
    if (diferencia && !motivo.value.trim()) return mostrarError(arqueo, "Explica la diferencia para cerrar la caja.");
    confirmarAccion("Cerrar mi caja", `Efectivo contado ${dinero(contado.valueAsNumber)} · Diferencia ${dinero(diferencia)}.`,
      "Cerrar caja", () => accion(arqueo.querySelector("button:not([type])"), () => actualizar("cerrar-caja",
        { caja: propia.id, contado: contado.valueAsNumber, motivo: motivo.value }, "Caja cerrada."), arqueo));
  });
}
