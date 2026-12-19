/* Las proyecciones vienen del servidor. Solo la composición abierta vive en memoria. */
import { leerEstado } from "./api.js";

export const buscar = (registros, id) => registros.find((registro) => registro.id === id);
export const nuevoPedido = () => ({ id: "", lineas: [], modalidad: "retiro", operacion: "venta", mesa: "", trabajador: "" });
export const estado = {
  carritos: {}, invalidaciones: new Map(), adminTab: "productos",
  catalogo: { busqueda: "", categoria: "", orden: "popular" },
};

export async function cargarEstado(vista, punto, automatico = false) {
  return leerEstado(vista, punto, automatico);
}
export function aplicarEstado(datos) {
  Object.assign(estado, datos);
}

export const usuarioActual = () => buscar(estado.usuarios, estado.usuario);
export const puntoActual = () => buscar(estado.puntos, estado.punto);
export const puntosActivos = () => estado.puntos.filter((punto) => punto.activo);
export const puntosVisibles = puntosActivos;

export function ofertaCompleta(id) {
  const oferta = buscar(estado.ofertas, id);
  const producto = oferta && buscar(estado.productos, oferta.producto);
  if (!producto) return null;
  return { ...oferta, nombre: producto.nombre, tipo: producto.tipo, opciones: producto.opciones, imagen: producto.imagen,
    activo: oferta.activo && producto.activo };
}

export function catalogoActual() {
  return estado.ofertas.map((oferta) => ofertaCompleta(oferta.id)).filter((oferta) => oferta?.activo);
}

export function carrito() {
  return estado.carritos[estado.punto] ??= nuevoPedido();
}

function noVigentes(pedido) {
  if (!estado.invalidaciones.has(pedido)) estado.invalidaciones.set(pedido, new Set());
  return estado.invalidaciones.get(pedido);
}

export function solicitudDeLinea(pedido, linea) {
  const oferta = ofertaCompleta(linea.oferta);
  return estado.precios.findLast((solicitud) => solicitud.pedido === pedido.id && solicitud.oferta === linea.oferta
    && !noVigentes(pedido).has(solicitud.id) && solicitud.cantidad === linea.cantidad
    && solicitud.original === oferta?.precio && solicitud.producto === oferta?.producto
    && ["pendiente", "aprobado"].includes(solicitud.estado));
}

export function invalidarPrecio(pedido, linea) {
  for (const solicitud of estado.precios) {
    if (solicitud.pedido === pedido.id && solicitud.oferta === linea.oferta) noVigentes(pedido).add(solicitud.id);
  }
}

export function vaciarCarrito(punto = estado.punto) {
  estado.invalidaciones.delete(estado.carritos[punto]);
  estado.carritos[punto] = nuevoPedido();
}

export function datosPedido(pedido) {
  const { id, modalidad, operacion, mesa, trabajador } = pedido;
  return { id, modalidad, operacion, mesa, trabajador, fila: pedido.fila, punto: estado.punto, descartar: [...noVigentes(pedido)],
    lineas: pedido.lineas.map((linea) => {
      const s = solicitudDeLinea(pedido, linea);
      return { ...linea, autorizacion: s?.estado === "aprobado" ? s.id : undefined };
    }),
  };
}

export function detalleCarrito(pedido) {
  return pedido.lineas.map((linea) => {
    const oferta = ofertaCompleta(linea.oferta);
    if (!oferta) return { ...linea, nombre: "Producto no disponible", activo: false, subtotal: 0 };
    const solicitud = solicitudDeLinea(pedido, linea);
    const precio = solicitud?.estado === "aprobado" ? solicitud.precio : oferta.precio;
    return { ...linea, nombre: oferta.nombre, imagen: oferta.imagen, tipo: oferta.tipo, producto: oferta.producto,
      base: oferta.precio, activo: oferta.activo, precio, especial: solicitud?.estado ?? "",
      subtotal: precio * linea.cantidad };
  });
}

export const sumar = (registros, fn) => registros.reduce((suma, registro) => suma + fn(registro), 0);
export const saldo = (linea) => linea.cantidad - linea.entregado;
export const pedidosDelPunto = () => estado.pedidos.filter((pedido) => pedido.punto === estado.punto && !pedido.anulado);
export const pedidoEnMesa = (id) => estado.pedidos.find((pedido) => pedido.mesa === id && !pedido.anulado);
export const cajaPropia = () => estado.cajas.find((caja) => caja.usuario === estado.usuario && caja.punto === estado.punto);
export const cajaAbierta = () => cajaPropia()?.abierta === true;
