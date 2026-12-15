import { avisar, mostrarError } from "./ui.js";

export class ErrorRed extends Error {}

async function solicitud(ruta, datos) {
  const opciones = { headers: { Accept: "application/json" } };
  if (datos !== undefined) {
    opciones.method = "POST";
    opciones.headers["Content-Type"] = "application/json";
    opciones.headers["X-CSRFToken"] = document.querySelector("#salir [name=csrfmiddlewaretoken]").value;
    opciones.body = JSON.stringify(datos);
  }
  let respuesta;
  try {
    respuesta = await fetch(ruta, opciones);
  } catch {
    throw new ErrorRed("Sin conexión con el punto de venta.");
  }
  if (respuesta.status === 401) {
    location.assign("/acceso/");
    throw new Error("Tu sesión terminó. Inicia sesión para continuar.");
  }
  if (respuesta.status === 423) {
    location.assign("/terminal/");
    throw new Error("Pasa una tarjeta para activar la terminal.");
  }
  if (respuesta.status >= 500) throw new ErrorRed("El servidor no confirmó el resultado. Intenta nuevamente.");
  const payload = await respuesta.json().catch(() => null);
  if (!respuesta.ok) {
    const error = new Error(payload?.error || "La solicitud no pudo completarse. Actualiza la página.");
    error.codigo = payload?.codigo;
    throw error;
  }
  if (payload === null) throw new ErrorRed("El servidor no devolvió un resultado válido.");
  return payload;
}

export function leerEstado(vista, punto, automatico = false) {
  const query = new URLSearchParams();
  if (vista) query.set("vista", vista);
  if (punto) query.set("punto", punto);
  if (automatico) query.set("actualizacion", "auto");
  return solicitud(`/api/estado/?${query}`);
}

function reautenticar() {
  const dialog = document.getElementById("reauth");
  if (dialog.open) return Promise.resolve(false);
  const form = dialog.querySelector("form");
  let confirmada = false;
  return new Promise((resolve) => {
    form.reset();
    mostrarError(form, "");
    form.querySelector("[data-cancelar]").onclick = () => dialog.close();
    form.onsubmit = async (event) => {
      event.preventDefault();
      const boton = form.querySelector('[type="submit"]');
      boton.disabled = true;
      try {
        await solicitud("/api/operaciones/reauth/", Object.fromEntries(new FormData(form)));
        confirmada = true;
        dialog.close();
      } catch (error) {
        mostrarError(form, error.message);
        form.elements.codigo.value = "";
      } finally {
        boton.disabled = false;
      }
    };
    dialog.addEventListener("close", () => {
      form.reset();
      form.onsubmit = null;
      resolve(confirmada);
    }, { once: true });
    dialog.showModal();
  });
}

export async function operar(nombre, datos = {}) {
  const ruta = `/api/operaciones/${nombre}/`;
  try {
    return await solicitud(ruta, datos);
  } catch (error) {
    if (error.codigo !== "reauth" || !await reautenticar()) throw error;
    return solicitud(ruta, datos);
  }
}

export async function accion(control, ejecutar, form) {
  if (control.disabled) return;
  control.disabled = true;
  control.setAttribute("aria-busy", "true");
  if (form) mostrarError(form, "");
  try {
    return await ejecutar();
  } catch (error) {
    if (form?.isConnected) mostrarError(form, error.message);
    else avisar(error.message);
  } finally {
    control.disabled = false;
    control.removeAttribute("aria-busy");
  }
}
