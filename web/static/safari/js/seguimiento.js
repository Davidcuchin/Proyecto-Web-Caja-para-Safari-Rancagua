import { dinero } from "./ui.js";

const seguimiento = document.querySelector("[data-seguimiento]");
const panel = seguimiento.querySelector("[data-situacion]");
const avisos = seguimiento.querySelector("[data-panel-avisos]");
const formulario = seguimiento.querySelector("[data-activar-aviso]");
const feedback = seguimiento.querySelector("[data-mensaje-aviso]");
const conexion = seguimiento.querySelector("[data-conexion]");
let comprobando = false;
let terminal = ["entregado", "anulado"].includes(panel.dataset.situacion);

seguimiento.querySelectorAll("[data-clp]").forEach((campo) => {
  campo.textContent = dinero(Number(campo.textContent));
});

function mostrarEstado({ estado, titulo, mensaje }) {
  if (panel.dataset.situacion === estado) return;
  panel.dataset.situacion = estado;
  panel.querySelector("[data-titulo]").textContent = titulo;
  panel.querySelector("[data-mensaje]").textContent = mensaje;
  if (avisos) avisos.hidden = estado !== "preparando";
  terminal = estado === "entregado" || estado === "anulado";
}

async function actualizar() {
  if (terminal || document.hidden || comprobando) return;
  comprobando = true;
  try {
    const respuesta = await fetch(seguimiento.dataset.estado, { cache: "no-store" });
    if (respuesta.status === 404) {
      terminal = true;
      conexion.textContent = "Este enlace de seguimiento venció.";
      conexion.hidden = false;
      if (avisos) avisos.hidden = true;
      return;
    }
    if (!respuesta.ok) throw new Error();
    mostrarEstado(await respuesta.json());
    conexion.hidden = true;
  } catch {
    conexion.textContent = "Reconectando para consultar el estado del pedido…";
    conexion.hidden = false;
  } finally {
    comprobando = false;
  }
}

if (!terminal) {
  const intervalo = setInterval(() => {
    if (terminal) clearInterval(intervalo);
    else actualizar();
  }, 5000);
  document.addEventListener("visibilitychange", actualizar);
  window.addEventListener("pageshow", actualizar);
}

function claveNavegador(clave) {
  const base64 = clave.replace(/-/g, "+").replace(/_/g, "/");
  return Uint8Array.from(atob(base64.padEnd(Math.ceil(base64.length / 4) * 4, "=")), (letra) => letra.charCodeAt(0));
}

if (formulario) {
  const boton = formulario.querySelector("button");
  const compatible = "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
  if (!compatible) {
    formulario.hidden = true;
    feedback.textContent = "Puedes seguir el pedido aquí. Para recibir avisos en segundo plano, prueba en Chrome para Android.";
  } else {
    navigator.serviceWorker.register(seguimiento.dataset.worker)
      .then(() => navigator.serviceWorker.ready)
      .then((registro) => {
        boton.disabled = false;
        formulario.addEventListener("submit", async (evento) => {
          evento.preventDefault();
          boton.disabled = true;
          try {
            if (await Notification.requestPermission() !== "granted") {
              feedback.textContent = "Puedes consultar el pedido en esta página.";
              return;
            }
            const clave = claveNavegador(seguimiento.dataset.clave);
            let suscripcion = await registro.pushManager.getSubscription();
            if (suscripcion?.options.applicationServerKey &&
                new Uint8Array(suscripcion.options.applicationServerKey).join(",") !== clave.join(",")) {
              await suscripcion.unsubscribe();
              suscripcion = null;
            }
            suscripcion ??= await registro.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: clave });
            const respuesta = await fetch(seguimiento.dataset.avisos, {
              method: "POST",
              headers: { "Content-Type": "application/json", "X-CSRFToken": formulario.elements.csrfmiddlewaretoken.value },
              body: JSON.stringify(suscripcion.toJSON()),
            });
            if (!respuesta.ok) throw new Error();
            mostrarEstado(await respuesta.json());
            formulario.hidden = true;
            feedback.textContent = "Aviso activado. Te notificaremos cuando el pedido esté listo.";
          } catch {
            feedback.textContent = "No se pudo activar el aviso. Puedes seguir el pedido aquí o volver a intentarlo.";
          } finally {
            boton.disabled = false;
          }
        });
      })
      .catch(() => {
        formulario.hidden = true;
        feedback.textContent = "El estado se actualiza en esta página.";
      });
  }
}
