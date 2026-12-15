import { icon } from "./icons.js";
import { aplicarEstado, cargarEstado, estado, puntosVisibles, usuarioActual, vaciarCarrito } from "./estado.js";
import { abrirDialogo, avisar, esc, titulo, vacio } from "./ui.js";
import { venta } from "./screens/venta.js";
import { actualizarTiempoMesas, cocina, entregas, mesas } from "./screens/atencion.js";
import { caja } from "./screens/caja.js";
import { administracion, autorizaciones } from "./screens/admin.js";
import { perfil, reportes } from "./screens/gestion.js";

const pantallas = {
  venta: { label: "Venta", pintar: venta },
  mesas: { label: "Mesas", pintar: mesas },
  entregas: { label: "Entregas", pintar: entregas },
  caja: { label: "Caja", pintar: caja },
  perfil: { label: "Perfil", pintar: perfil },
  cocina: { label: "Cocina", pintar: cocina },
  administracion: { label: "Administración", pintar: administracion },
  reportes: { label: "Reportes", pintar: reportes },
  autorizaciones: { label: "Autorizaciones", pintar: autorizaciones },
};
const porRol = {
  cajero: ["venta", "mesas", "entregas", "caja", "perfil"],
  mesero: ["venta", "mesas", "perfil"],
  chef: ["cocina", "perfil"],
  admin: ["administracion", "reportes", "autorizaciones", "perfil"],
};
const punto = document.getElementById("punto");
const puntoGlobal = document.getElementById("punto-global");
const reloj = document.getElementById("hora-local");
const navegacion = document.getElementById("navegacion");
const contenido = document.getElementById("contenido");
let actual = "";
const actualizar = document.getElementById("actualizar");

const horaChile = new Intl.DateTimeFormat("es-CL", {
  timeZone: "America/Santiago", day: "2-digit", month: "short", year: "numeric",
  hour: "2-digit", minute: "2-digit", hourCycle: "h23",
});
function actualizarReloj() {
  const ahora = new Date();
  const partes = Object.fromEntries(horaChile.formatToParts(ahora).map(({ type, value }) => [type, value]));
  reloj.dateTime = ahora.toISOString();
  reloj.textContent = `${partes.day} ${partes.month.replace(".", "")} ${partes.year}, ${partes.hour}:${partes.minute}`;
}

function pintarNavegacion() {
  const usuario = usuarioActual();
  const nombre = usuario.nombre.trim().split(/\s+/)[0];
  navegacion.hidden = false;
  navegacion.innerHTML = porRol[usuario.rol].map((key) => {
    const etiqueta = key === "perfil" ? `Perfil (${nombre})` : pantallas[key].label;
    return `<a href="#${key}" ${key === actual ? 'aria-current="page"' : ""} title="${esc(etiqueta)}">
      ${icon(key)}<span>${esc(etiqueta)}</span></a>`;
  }).join("");
}

function actualizarContexto() {
  const user = usuarioActual();
  const puntos = puntosVisibles();
  if (!puntos.some((item) => item.id === estado.punto)) estado.punto = puntos[0]?.id ?? "";
  const nombrePunto = puntos.find((item) => item.id === estado.punto)?.nombre ?? "Sin punto";
  punto.hidden = user.rol === "admin";
  puntoGlobal.hidden = user.rol !== "admin";
  punto.disabled = !puntos.length;
  punto.innerHTML = `${icon("mapa")}<span>${esc(nombrePunto)}</span>`;
  punto.setAttribute("aria-label", `Punto de atención: ${nombrePunto}`);
}

let navegacionPendiente = 0;
let lecturaOperativa = 0;
let consultandoAtencion = false;
let falloAtencion = false;
const vistasEnVivo = ["cocina", "entregas", "mesas"];

async function refrescar(vista = actual, puntoId = estado.punto) {
  const numero = navegacionPendiente;
  const lectura = ++lecturaOperativa;
  const datos = await cargarEstado(vista, usuarioActual().rol === "admin" ? "" : puntoId);
  if (numero !== navegacionPendiente || lectura !== lecturaOperativa || (puntoId && puntoId !== estado.punto)) return false;
  const nombreAnterior = usuarioActual().nombre;
  aplicarEstado(datos);
  actualizarContexto();
  if (usuarioActual().nombre !== nombreAnterior) pintarNavegacion();
  return true;
}

function pantallaOcupada() {
  return document.hidden || actualizar.disabled || document.querySelector("dialog[open], #contenido [aria-busy=true]")
    || (contenido.contains(document.activeElement) && document.activeElement.matches("input, select, textarea"));
}

async function actualizarAtencion() {
  const vista = actual;
  const puntoId = estado.punto;
  if (!vistasEnVivo.includes(vista) || !puntoId || consultandoAtencion || pantallaOcupada()) return;
  const numero = navegacionPendiente;
  const lectura = lecturaOperativa;
  const vigente = () => numero === navegacionPendiente && lectura === lecturaOperativa && puntoId === estado.punto;
  consultandoAtencion = true;
  try {
    const datos = await cargarEstado(vista, puntoId, true);
    if (!vigente() || pantallaOcupada()) return;
    const cambio = ["pedidos", "mesas", "anulaciones", "puntos", "usuarios"].some((campo) =>
      JSON.stringify(datos[campo]) !== JSON.stringify(estado[campo]));
    if (cambio) {
      const foco = contenido.contains(document.activeElement) ? document.activeElement.dataset.foco : "";
      aplicarEstado(datos);
      actualizarContexto();
      if (puntoId !== estado.punto) {
        await mostrar(vista);
        return;
      }
      pantallas[vista].pintar(contenido, () => numero === navegacionPendiente && refrescar(vista, estado.punto));
      if (foco) {
        const control = contenido.querySelector(`[data-foco="${CSS.escape(foco)}"]:not(:disabled)`);
        (control?.getClientRects().length ? control : contenido).focus({ preventScroll: true });
      }
    }
    if (vista === "mesas") actualizarTiempoMesas(contenido);
    if (falloAtencion) avisar("Pantalla sincronizada.");
    falloAtencion = false;
  } catch (error) {
    if (vigente() && !falloAtencion) {
      avisar(`Actualización pendiente. ${error.message}`);
      falloAtencion = true;
    }
  } finally {
    consultandoAtencion = false;
  }
}

async function mostrar(clave, conFoco = false) {
  const permitidas = porRol[usuarioActual().rol];
  actual = permitidas.includes(clave) ? clave : permitidas[0];
  const numero = ++navegacionPendiente;
  falloAtencion = false;
  actualizar.disabled = true;
  const vista = actual;
  if (location.hash !== `#${vista}`) history.replaceState(null, "", `#${vista}`);
  pintarNavegacion();
  const pantalla = pantallas[vista];
  const puntoId = estado.punto;
  document.title = `${pantalla.label} · Parque Safari`;
  contenido.innerHTML = titulo(pantalla.label) + '<section class="workspace"><p class="panel" role="status">Cargando…</p></section>';
  try {
    const datos = await cargarEstado(vista, usuarioActual().rol === "admin" ? "" : puntoId);
    if (numero !== navegacionPendiente) return;
    aplicarEstado(datos);
    actualizarContexto();
    if (!estado.punto && ["venta", "mesas", "entregas", "caja", "cocina"].includes(vista)) {
      contenido.innerHTML = titulo(pantalla.label) + `<section class="panel workspace">${vacio("Este perfil no tiene puntos de atención disponibles.")}</section>`;
    } else {
      pantalla.pintar(contenido, () => numero === navegacionPendiente && refrescar(vista, estado.punto));
      actualizar.disabled = false;
    }
    if (conFoco) {
      window.scrollTo(0, 0);
      contenido.focus({ preventScroll: true });
    }
  } catch (error) {
    if (numero === navegacionPendiente) presentarError(error, () => mostrar(vista));
  }
}

function presentarError(error, reintentar) {
  contenido.innerHTML = `<section class="panel stack"><p role="alert">${esc(error.message)}</p>
    <div><button type="button">Reintentar</button></div></section>`;
  contenido.querySelector("button").addEventListener("click", reintentar);
}

function restablecerFiltros() {
  estado.catalogo = { busqueda: "", categoria: "", orden: "popular" };
}

punto.addEventListener("click", () => {
  const puntos = puntosVisibles();
  abrirDialogo("Punto de atención", `<div class="stack punto-lista">${puntos.map((item) => 
    `<button class="soft" type="button" data-punto="${esc(item.id)}" aria-pressed="${item.id === estado.punto}">
      ${icon("mapa")}<span>${esc(item.nombre)}</span>${item.id === estado.punto ? icon("check") : ""}</button>`).join("")}</div>`, (dialog) => {
    dialog.querySelectorAll("[data-punto]").forEach((control) => control.addEventListener("click", () => {
      dialog.close();
      if (estado.punto === control.dataset.punto) return;
      if (!estado.carritos[estado.punto]?.intento) vaciarCarrito();
      estado.punto = control.dataset.punto;
      restablecerFiltros();
      mostrar(actual);
    }));
  });
});

document.querySelector(".skip").addEventListener("click", (event) => {
  event.preventDefault();
  contenido.focus();
});

async function iniciar() {
  try {
    const puntoInicial = document.querySelector("#bloquear-terminal")
      ? new URLSearchParams(location.search).get("punto") : null;
    aplicarEstado(await cargarEstado("", puntoInicial));
    actualizarContexto();
    await mostrar(location.hash.slice(1));
  } catch (error) {
    presentarError(error, iniciar);
  }
}

actualizar.addEventListener("click", () => {
  if (actual) mostrar(actual);
});

window.addEventListener("hashchange", () => {
  if (actual) mostrar(location.hash.slice(1), true);
});
iniciar();
actualizarReloj();
window.setInterval(actualizarReloj, 1000 * 30);
window.setInterval(actualizarAtencion, 5000);
