import { accion, operar } from "../api.js";
import { roles, tipos } from "../dominio.js";
import { buscar, estado, puntosActivos } from "../estado.js";
import {
  abrirDialogo, avisar, cancelar, confirmarAccion, desdeDialogo, dinero, errorCampo, esc,
  eventoClick, insignia, opcion, opciones, tabla, titulo, vacio,
} from "../ui.js";
import { verComprobante } from "./atencion.js";
import { conectarTeclado, teclado } from "../teclado.js";

const catalogos = {
  productos: { nombre: "Productos", columnas: ["Producto", "Tipo"], campos: [
    ["nombre", "Nombre", "text"], ["tipo", "Tipo", "tipo"],
  ], celdas: (r) => [r.nombre, tipos[r.tipo]] },
  puntos: { nombre: "Puntos de venta", columnas: ["Punto", "Servicio en mesa"], campos: [
    ["nombre", "Nombre", "text"], ["mesas", "Utiliza mesas", "checkbox"],
  ], celdas: (r) => [r.nombre, r.mesas ? "Sí" : "No"] },
  ofertas: { nombre: "Ofertas por punto", columnas: ["Producto", "Punto", "Precio"], campos: [
    ["punto", "Punto de venta", "punto"], ["producto", "Producto", "producto"], ["precio", "Precio en CLP", "number"],
  ], celdas: (r) => [buscar(estado.productos, r.producto)?.nombre, nombrePunto(r.punto), dinero(r.precio)] },
  mesas: { nombre: "Mesas", columnas: ["Código", "Punto"], campos: [
    ["codigo", "Código (A1 a H7)", "codigoMesa"], ["punto", "Punto de venta", "puntoMesa"],
  ], celdas: (r) => [r.codigo, nombrePunto(r.punto)] },
  usuarios: { nombre: "Usuarios", columnas: ["Nombre", "Usuario", "Perfil", "Puntos"], campos: [
    ["nombre", "Nombre", "text"], ["cuenta", "Usuario", "cuenta"], ["rol", "Perfil", "rol"], ["puntos", "Puntos asignados", "puntos"],
  ], celdas: (r) => [r.nombre, r.cuenta, roles[r.rol], r.rol === "admin" ? "Gestión global" : r.puntos.map(nombrePunto).join(", ")] },
  trabajadores: { nombre: "Trabajadores", columnas: ["Nombre", "Código interno"], campos: [
    ["nombre", "Nombre", "text"], ["codigo", "Código interno", "codigo"],
  ], celdas: (r) => [r.nombre, r.codigo] },
};
const nombrePunto = (id) => buscar(estado.puntos, id)?.nombre ?? "Punto sin nombre";
const catalogosTitulos = Object.entries(catalogos).map(([clave, valor]) => [clave, valor.nombre]);

function campoAdmin([nombre, label, tipo], registro) {
  const valor = registro?.[nombre] ?? "";
  if (tipo === "checkbox") return `<label class="check"><input type="checkbox" name="${nombre}" ${valor ? "checked" : ""}>${label}</label>`;
  if (tipo === "puntos") return `<fieldset><legend>${label}</legend>
    ${puntosActivos().map((punto) => `<label class="check"><input type="checkbox" name="${nombre}"
      value="${esc(punto.id)}" ${valor.includes(punto.id) ? "checked" : ""}>${esc(punto.nombre)}</label>`).join("")}</fieldset>`;
  const listas = {
    punto: () => puntosActivos(),
    puntoMesa: () => puntosActivos().filter((punto) => punto.mesas),
    producto: () => estado.productos.filter((item) => item.activo),
    rol: () => Object.entries(roles).map(([id, nombre]) => ({ id, nombre })),
    tipo: () => Object.entries(tipos).map(([id, nombre]) => ({ id, nombre })),
  };
  if (tipo in listas) {
    const deshabilitado = nombre === "rol" && registro?.id === estado.usuario;
    return `<label>${label}<select name="${nombre}" required ${deshabilitado ? "disabled" : ""}>
      ${opcion("", "Seleccione", valor)}${opciones(listas[tipo](), valor)}</select></label>`;
  }
  if (tipo === "number") return `<label>${label}<input name="${nombre}" type="number" inputmode="none" step="1" min="1" max="999999999" required value="${esc(valor)}"></label>`;
  const maximo = tipo === "codigoMesa" ? 2 : 90;
  const restricciones = {
    codigoMesa: 'pattern="[A-Ha-h][1-7]" placeholder="Ej. A1"',
    cuenta: 'pattern="[a-zA-Z0-9._\\-]+" title="Usa letras, números, puntos, guiones o guiones bajos." autocomplete="off"',
  };
  return `<label>${label}<input name="${nombre}" maxlength="${maximo}" value="${esc(valor)}" required ${restricciones[tipo] ?? ""}></label>`;
}

function cambiosAdmin(form, catalogo, registro) {
  const datos = {};
  for (const [nombre, , tipo] of catalogo.campos) {
    const control = form.elements[nombre];
    if (tipo === "puntos") datos[nombre] = new FormData(form).getAll(nombre);
    else if (tipo === "number") datos[nombre] = control.valueAsNumber;
    else if (tipo === "checkbox") datos[nombre] = control.checked;
    else if (control.disabled) datos[nombre] = registro[nombre];
    else datos[nombre] = control.value.trim();
  }
  if (datos.codigo) datos.codigo = datos.codigo.toUpperCase();
  return datos;
}

const recursos = {
  productos: "producto", puntos: "punto", ofertas: "oferta", mesas: "mesa", usuarios: "usuario",
  trabajadores: "trabajador",
};

function editarRegistro(clave, registro, root, sincronizar) {
  const catalogo = catalogos[clave];
  const numerico = catalogo.campos.some(([, , tipo]) => tipo === "number");
  abrirDialogo(registro ? `Editar · ${catalogo.nombre}` : `Nuevo registro · ${catalogo.nombre}`, `
    <form class="${numerico ? "paso-layout" : "stack"}"><div class="stack paso-principal">${catalogo.campos.map((def) => campoAdmin(def, registro)).join("")}
      ${clave === "usuarios" && !registro ? '<p class="muted">Soporte técnico habilita la contraseña inicial de la cuenta.</p>' : ""}
      ${errorCampo}</div>${numerico ? teclado : ""}<div class="row actions acciones-paso">${cancelar}<button>Guardar cambios</button></div></form>`,
  (dialog) => {
    if (numerico) conectarTeclado(dialog, () => dialog.querySelector('input[type="number"]'));
    desdeDialogo(dialog, (form) => accion(form.querySelector("button:not([type])"), async () => {
    const campos = cambiosAdmin(form, catalogo, registro);
    await operar("guardar-registro", { recurso: recursos[clave], id: registro?.id, campos });
    dialog.close();
    if (await sincronizar()) administracion(root, sincronizar);
    avisar("Registro actualizado.");
    }, form));
  }, numerico ? "dialogo-numero" : "");
}

function anularRegistro(clave, registro, root, sincronizar) {
  abrirDialogo("Anular registro", `<form class="stack"><p>El registro se conservará en el historial.</p>
    <label>Motivo<textarea name="motivo" maxlength="200" required></textarea></label>
    ${errorCampo}<div class="row actions">${cancelar}<button>Confirmar anulación</button></div></form>`, (dialog) =>
    desdeDialogo(dialog, (form) => accion(form.querySelector("button:not([type])"), async () => {
      await operar("anular-registro", { recurso: recursos[clave], id: registro.id, motivo: form.elements.motivo.value });
      dialog.close();
      if (await sincronizar()) administracion(root, sincronizar);
      avisar("Registro anulado.");
    }, form)));
}

function listarComprobantes() {
  const pedidos = estado.pedidos;
  const filas = pedidos.map((pedido) => [
    `${pedido.id}-COMPROBANTE`, esc(nombrePunto(pedido.punto)), dinero(pedido.total),
    insignia(pedido.anulado ? "Anulado" : "Confirmado", Boolean(pedido.anulado)),
    `<button class="soft" type="button" data-ver="${pedido.id}">Consultar</button>`,
  ]);
  return filas.length ? tabla(["Folio", "Punto", "Total", "Estado", "Acciones"], filas, "Comprobantes") : vacio("Todavía no hay comprobantes.");
}

export function administracion(root, sincronizar) {
  const clave = estado.adminTab;
  const catalogo = catalogos[clave];
  const registros = catalogo ? estado[clave] : [];
  const filas = registros.map((registro) => [
    ...catalogo.celdas(registro).map(esc),
    insignia(registro.activo ? "Activo" : "Anulado", !registro.activo),
    clave === "mesas" && !registro.activo
      ? `<button type="button" class="soft" data-reactivar="${esc(registro.id)}">Reactivar</button>`
      : `<div class="row">
        <button type="button" class="soft" data-editar="${esc(registro.id)}" ${registro.activo ? "" : "disabled"}>Editar</button>
        <button type="button" class="danger" data-anular="${esc(registro.id)}" ${registro.activo ? "" : "disabled"}>Anular</button>
      </div>`,
  ]);
  root.innerHTML = titulo("Administración", "Mantención de catálogos, puntos y personas.") + `<section class="workspace">
    <div class="tabs" role="group" aria-label="Secciones de administración">${[...catalogosTitulos, ["comprobantes", "Comprobantes"]]
      .map(([id, label]) => `<button class="soft" type="button" data-seccion="${id}" aria-pressed="${id === clave}">${label}</button>`).join("")}</div>
    <article class="panel stack"><div class="between"><h2>${catalogo?.nombre ?? "Comprobantes"}</h2>
      ${catalogo ? '<button type="button" data-nuevo>Nuevo registro</button>' : ""}</div>
      ${!catalogo ? listarComprobantes() : filas.length ? tabla([...catalogo.columnas, "Estado", "Acciones"], filas, catalogo.nombre)
        : vacio("No hay registros en esta sección.")}
    </article></section>`;
  const panel = root.querySelector(".workspace");
  eventoClick(panel, "[data-seccion]", (button) => {
    estado.adminTab = button.dataset.seccion;
    administracion(root, sincronizar);
    root.querySelector('[aria-pressed="true"]').focus();
  });
  eventoClick(panel, "[data-nuevo]", () => editarRegistro(clave, null, root, sincronizar));
  eventoClick(panel, "[data-editar]", (button) => editarRegistro(clave, buscar(registros, button.dataset.editar), root, sincronizar));
  eventoClick(panel, "[data-anular]", (button) => anularRegistro(clave, buscar(registros, button.dataset.anular), root, sincronizar));
  eventoClick(panel, "[data-reactivar]", (button) => {
    const mesa = buscar(registros, button.dataset.reactivar);
    confirmarAccion(`Reactivar mesa ${mesa.codigo}`, "La mesa quedará disponible para nuevas ventas.", "Reactivar mesa",
      () => accion(button, async () => {
        await operar("reactivar-mesa", { id: mesa.id });
        if (await sincronizar()) administracion(root, sincronizar);
        avisar(`Mesa ${mesa.codigo} disponible.`);
      }));
  });
  eventoClick(panel, "[data-ver]", (button) => accion(button, () => verComprobante(buscar(estado.pedidos, Number(button.dataset.ver)))));
}

const estadosSolicitud = {
  pendiente: "Pendiente", aprobado: "Aprobado", rechazado: "Rechazado", vencido: "Vencido",
};

export function autorizaciones(root, sincronizar) {
  const solicitudes = [
    ...estado.precios.map((solicitud) => ({ solicitud, tipo: "precio" })),
    ...estado.anulaciones.map((solicitud) => ({ solicitud, tipo: "anulacion" })),
  ];
  const filas = solicitudes.map(({ solicitud: s, tipo }, index) => {
    const precio = tipo === "precio";
    return [
      precio ? `<p>${esc(s.nombre)}</p><small>${s.cantidad} un. · ${dinero(s.original)} → ${dinero(s.precio)} por unidad</small>`
        : `Anulación de pedido ${s.pedido}`,
      esc(nombrePunto(s.punto)), `<p>${esc(s.motivo)}</p>`, insignia(estadosSolicitud[s.estado], s.estado === "pendiente"),
      s.estado === "pendiente" ? `<div class="row"><button type="button" data-indice="${index}" data-decision="aprobado">
        ${precio ? "Aprobar precio" : "Aprobar anulación"}</button>
        <button type="button" class="soft" data-indice="${index}" data-decision="rechazado">Rechazar</button></div>` : "—",
    ];
  });
  root.innerHTML = titulo("Autorizaciones", "Revisión de precios especiales y solicitudes de anulación.") +
    `<section class="workspace"><div class="panel">${filas.length
      ? tabla(["Solicitud", "Punto", "Motivo", "Estado", "Acciones"], filas, "Solicitudes")
      : vacio("No hay solicitudes de autorización.")}</div></section>`;
  eventoClick(root.querySelector(".workspace"), "[data-decision]", (button) => {
    const { solicitud } = solicitudes[Number(button.dataset.indice)];
    const aprobar = button.dataset.decision === "aprobado";
    const etiqueta = aprobar ? "Aprobar" : "Rechazar";
    abrirDialogo(`${etiqueta} solicitud`, `<form class="stack"><p>${esc(solicitud.motivo)}</p>
      <label>Motivo de la decisión<textarea name="motivo" maxlength="200" required></textarea></label>
      ${errorCampo}<div class="row actions">${cancelar}<button>${etiqueta}</button></div></form>`, (dialog) =>
      desdeDialogo(dialog, (form) => accion(form.querySelector("button:not([type])"), async () => {
        const respuesta = await operar("resolver", { id: solicitud.id, aprobar, motivo: form.elements.motivo.value });
        dialog.close();
        if (await sincronizar()) autorizaciones(root, sincronizar);
        avisar(`Estado de la solicitud: ${estadosSolicitud[respuesta.estado]}.`);
      }, form)));
  });
}
