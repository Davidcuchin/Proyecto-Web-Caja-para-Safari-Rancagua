import { icon } from "./icons.js";

const clp = new Intl.NumberFormat("es-CL", { style: "currency", currency: "CLP", useGrouping: "always" });
const time = new Intl.DateTimeFormat("es-CL", { hour: "2-digit", minute: "2-digit", timeZone: "America/Santiago" });
export const dinero = (valor) => clp.format(valor);
export const hora = (valor) => time.format(new Date(valor));
export const fecha = (iso) => iso.split("-").reverse().join("-");
export const esc = (value) => String(value ?? "").replace(/[&<>"']/g,
  (key) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[key]);

export function opcion(value, label, current = "", disabled = false) {
  return `<option value="${esc(value)}" ${value === current ? "selected" : ""} ${disabled ? "disabled" : ""}>${esc(label)}</option>`;
}

export function opciones(registros, current, etiqueta = "nombre") {
  return registros.map((row) => opcion(row.id, row[etiqueta], current)).join("");
}

export function titulo(nombre, detalle = "") {
  return `<div class="page-heading"><h1>${esc(nombre)}</h1>${detalle ? `<p>${esc(detalle)}</p>` : ""}</div>`;
}

export const vacio = (mensaje) => `<p class="empty">${esc(mensaje)}</p>`;
export const insignia = (texto, alerta = false) => `<span class="badge${alerta ? " warm" : ""}">${esc(texto)}</span>`;
export const metrica = (etiqueta, valor) => `<div class="metric"><small>${esc(etiqueta)}</small><strong>${esc(valor)}</strong></div>`;

export function tabla(encabezados, filas, tituloTabla) {
  return `<div class="table-wrap" role="region" aria-label="${esc(tituloTabla)}" tabindex="0">
    <table><thead><tr>${encabezados.map((texto) => `<th scope="col">${esc(texto)}</th>`).join("")}</tr></thead>
    <tbody>${filas.map((fila) => `<tr>${fila.map((celda) => `<td>${celda}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}

let avisoTimer;
export function avisar(mensaje) {
  const status = document.getElementById("aviso");
  clearTimeout(avisoTimer);
  status.textContent = mensaje;
  avisoTimer = setTimeout(() => { status.textContent = ""; }, 4200);
}

export function mostrarError(form, mensaje) {
  const feedback = form.querySelector("[data-error]");
  feedback.hidden = !mensaje;
  feedback.textContent = mensaje;
}

export const errorCampo = '<p class="feedback" role="alert" data-error hidden></p>';
export const cancelar = '<button class="soft" type="button" data-cancelar>Volver</button>';

let devolverFoco;
export function abrirDialogo(tituloDialogo, contenido, abrir, variante = "") {
  const dialog = document.getElementById("dialogo");
  if (!dialog.open) {
    devolverFoco = document.activeElement;
    dialog.addEventListener("close", () => {
      if (dialog.open) return;
      if (devolverFoco?.isConnected) devolverFoco.focus();
      else document.querySelector("main")?.focus();
      devolverFoco = null;
    }, { once: true });
  }
  dialog.className = variante;
  dialog.oncancel = null;
  dialog.innerHTML = `<div class="between dialog-heading"><h2 id="titulo-dialogo">${esc(tituloDialogo)}</h2>
    <button class="quiet" type="button" data-cancelar aria-label="Cerrar ventana">${icon("close")}</button></div>${contenido}`;
  dialog.querySelectorAll("[data-cancelar]").forEach((button) => button.addEventListener("click", () => dialog.close()));
  if (!dialog.open) dialog.showModal();
  else dialog.querySelector("[data-cancelar]")?.focus();
  abrir?.(dialog);
}

export function confirmarAccion(nombre, texto, etiqueta, confirmar) {
  abrirDialogo(nombre, `<div class="stack"><p>${esc(texto)}</p><div class="row actions">
    ${cancelar}<button type="button" data-confirmar>${esc(etiqueta)}</button></div></div>`, (dialog) => {
    dialog.querySelector("[data-confirmar]").addEventListener("click", () => {
      dialog.close();
      confirmar();
    });
  });
}

export function desdeDialogo(dialog, callback) {
  dialog.querySelector("form").addEventListener("submit", (event) => {
    event.preventDefault();
    callback(event.currentTarget);
  });
}

export function eventoClick(root, selector, callback) {
  root.addEventListener("click", (event) => {
    const control = event.target.closest(selector);
    if (control && root.contains(control)) callback(control, event);
  });
}

export function normalizar(texto) {
  return texto.toLocaleLowerCase("es-CL").normalize("NFD").replace(/\p{Diacritic}/gu, "");
}
