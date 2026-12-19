import { dinero, esc, hora } from "./ui.js";
import { icon } from "./icons.js";

const $ = (selector) => document.querySelector(selector);
const ofertas = JSON.parse($("#catalogo").textContent);
const producto = (id) => ofertas.find((o) => o.id === id);
const limite = Number($("#menu").dataset.maximo);
const categorias = { todas: "Todo", elaborado: "Cocina", terminado: "Barra", actividad: "Actividades" };
const almacenamiento = "safari:fila:" + location.pathname;
const cantidad = (grupos) => grupos.reduce((n, grupo) => n + grupo.cantidad, 0);
const total = (lineas) => lineas.reduce((n, linea) => n + linea.precio * linea.cantidad, 0);
const foto = (o) => o.imagen ? `<img alt="" src="${esc(new URL("../img/productos/" + encodeURIComponent(o.imagen), import.meta.url).href)}">` : icon("box");
let grupos = [];
let solicitud;
let categoria = "todas";
let reloj;
let enviando = false;

function mostrar(id) {
  for (const seccion of document.querySelectorAll("#menu > section")) seccion.hidden = seccion.id !== id;
  $("#" + id + " h1").focus({ preventScroll: true });
  window.scrollTo(0, 0);
}

function catalogo() {
  const tipos = new Set(ofertas.map((o) => o.tipo));
  $("#filtros").innerHTML = Object.entries(categorias).filter(([tipo]) => tipo === "todas" || tipos.has(tipo))
    .map(([tipo, nombre]) => `<button data-tipo="${tipo}" aria-pressed="${tipo === categoria}">${nombre}</button>`).join("");
  $("#filtros").hidden = tipos.size < 2;
  $("#productos").innerHTML = ofertas.filter((o) => categoria === "todas" || o.tipo === categoria).map((o) => {
    const n = cantidad(grupos.filter((g) => g.oferta === o.id));
    return `<button data-oferta="${o.id}" aria-label="Agregar ${esc(o.nombre)}, ${dinero(o.precio)}">
      <span class="visual">${foto(o)}${n ? `<small>× ${n}</small>` : ""}</span>
      <strong>${esc(o.nombre)}</strong>
      <span class="precio">${dinero(o.precio)}${icon("plus")}</span></button>`;
  }).join("");
  $(".pie").hidden = !grupos.length;
  $("#ver").innerHTML = `<small>${cantidad(grupos)}</small><span>Ver pedido</span>${dinero(total(detalle()))}${icon("arrow")}`;
  $("#estado").textContent = !ofertas.length ? "Por ahora no hay productos disponibles en este punto."
    : cantidad(grupos) >= limite ? `Llegaste al máximo de ${limite} unidades. Revisa tu pedido.` : "";
}

function detalle() {
  return grupos.map((g) => ({ ...producto(g.oferta), cantidad: g.cantidad, nota: g.opciones.join(", ") }));
}

function filas(lineas, editable) {
  return lineas.map((l, i) => `<div class="lista">
    ${editable ? foto(l) : ""}
    <div><strong>${l.cantidad} × ${esc(l.nombre)}</strong>
      ${l.nota ? `<small>${esc(l.nota)}</small>` : ""}
      ${(l.preparaciones || []).map((p) => `<small>${p.cantidad} × ${esc(p.observacion || "Sin cambios")}</small>`).join("")}
      ${editable ? `<button class="quiet" data-editar="${i}">Editar</button><button class="quiet" data-quitar="${i}">Quitar</button>` : ""}
    </div><b>${dinero(l.precio * l.cantidad)}</b></div>`).join("");
}

function resumen() {
  $(".feedback").hidden = true;
  $("#seleccion").innerHTML = filas(detalle(), true);
  $("#total").textContent = dinero(total(detalle()));
  mostrar("resumen");
}

function modificar(oferta, indice = -1) {
  const actual = grupos[indice];
  const maximo = limite - cantidad(grupos) + (actual?.cantidad || 0);
  if (!maximo) return resumen();
  const modal = $("#opciones");
  let n = actual?.cantidad || 1;
  $("#foto").innerHTML = foto(oferta);
  $("#nombre").textContent = oferta.nombre;
  $("fieldset").hidden = !oferta.opciones.length;
  $("#notas").innerHTML = oferta.opciones.map((nota) =>
    `<label><input type="checkbox" value="${esc(nota)}" ${actual?.opciones.includes(nota) ? "checked" : ""}>${esc(nota)}</label>`).join("");
  function actualizar() {
    $("#menos").disabled = n === 1;
    $("#mas").disabled = n === maximo;
    $("#unidades").textContent = n;
    $("#agregar").textContent = (actual ? "Guardar" : "Agregar") + " · " + dinero(n * oferta.precio);
  }
  $("#menos").onclick = () => { n--; actualizar(); };
  $("#mas").onclick = () => { n++; actualizar(); };
  actualizar();
  $("#variante").onsubmit = (evento) => {
    if (evento.submitter?.value !== "agregar") return;
    const opciones = [...document.querySelectorAll("#notas :checked")].map((input) => input.value);
    const igual = grupos.find((g) => g !== actual && g.oferta === oferta.id && g.opciones.join() === opciones.join());
    if (igual) {
      igual.cantidad += n;
      if (actual) grupos.splice(indice, 1);
    } else if (actual) Object.assign(actual, { cantidad: n, opciones });
    else grupos.push({ oferta: oferta.id, cantidad: n, opciones });
    solicitud = null;
    catalogo();
    if (actual) resumen();
  };
  modal.showModal();
}

$("#productos").onclick = (e) => {
  const boton = e.target.closest("[data-oferta]");
  if (boton) modificar(producto(Number(boton.dataset.oferta)));
};
$("#filtros").onclick = (e) => {
  if (!e.target.dataset.tipo) return;
  categoria = e.target.dataset.tipo;
  catalogo();
};
$("#ver").onclick = resumen;
$("#volver").onclick = () => mostrar("carta");
$("#seleccion").onclick = (e) => {
  if (enviando) return;
  const { editar, quitar } = e.target.dataset;
  if (editar !== undefined) modificar(producto(grupos[editar].oferta), Number(editar));
  if (quitar !== undefined) {
    grupos.splice(Number(quitar), 1);
    solicitud = null;
    catalogo();
    if (grupos.length) resumen();
    else mostrar("carta");
  }
};

function pase(datos) {
  const vence = new Date(datos.vence);
  const actualizar = () => {
    const minutos = Math.ceil((vence - Date.now()) / 60000);
    $("#vigencia").textContent = minutos > 0 ? `Válido hasta las ${hora(vence)} · ${minutos} min` : "El código venció. Arma otro pedido.";
    $("#codigo").textContent = minutos > 0 ? datos.codigo.slice(0, 3) + " " + datos.codigo.slice(3) : "Vencido";
    if (minutos <= 0) clearInterval(reloj);
  };
  $("#detalle").innerHTML = filas(datos.lineas, false);
  $("#importe").textContent = dinero(total(datos.lineas));
  reloj = setInterval(actualizar, 10000);
  actualizar();
  mostrar("pase");
}

$("#generar").onsubmit = async (e) => {
  e.preventDefault();
  if (enviando || !grupos.length) return;
  enviando = true;
  $(".feedback").hidden = true;
  const botones = $("#resumen").querySelectorAll("button");
  botones.forEach((b) => { b.disabled = true; });
  try {
    solicitud ??= [...crypto.getRandomValues(new Uint8Array(16))].map((n) => n.toString(16).padStart(2, "0")).join("");
    const respuesta = await fetch($("#menu").dataset.url, {
      method: "POST", headers: { "Content-Type": "application/json", "X-CSRFToken": e.target.elements.csrfmiddlewaretoken.value },
      body: JSON.stringify({ solicitud, grupos }),
    });
    const datos = await respuesta.json();
    if (!respuesta.ok) {
      if (respuesta.status === 409) solicitud = null;
      $(".feedback").textContent = datos.error || "Revisa tu pedido.";
      $(".feedback").hidden = false;
      return;
    }
    try { sessionStorage.setItem(almacenamiento, JSON.stringify(datos)); } catch { /* Navegación privada. */ }
    pase(datos);
  } catch {
    $(".feedback").textContent = "No pudimos obtener tu código. Revisa tu conexión y vuelve a intentarlo.";
    $(".feedback").hidden = false;
  } finally {
    enviando = false;
    botones.forEach((b) => { b.disabled = false; });
  }
};

$("#nuevo").onclick = () => {
  clearInterval(reloj);
  try { sessionStorage.removeItem(almacenamiento); } catch { /* Sin almacenamiento. */ }
  grupos = [];
  solicitud = null;
  categoria = "todas";
  catalogo();
  mostrar("carta");
};

catalogo();
try {
  const datos = JSON.parse(sessionStorage.getItem(almacenamiento));
  if (datos && Date.parse(datos.vence) > Date.now()) pase(datos);
} catch { /* Si no hay datos de esta pestaña, se conserva el menú. */ }
