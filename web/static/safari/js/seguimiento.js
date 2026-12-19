import { dinero } from "./ui.js";

const seguimiento = document.querySelector("[data-seguimiento]");
const panel = seguimiento.querySelector("[data-situacion]");
const avisos = seguimiento.querySelector("[data-panel-avisos]");
const formulario = seguimiento.querySelector("[data-activar-aviso]");
const feedback = seguimiento.querySelector("[data-mensaje-aviso]");
const conexion = seguimiento.querySelector("[data-conexion]");
let comprobando = false;
let sonido;
let activado = false;
let registroWorker;
const numero = seguimiento.dataset.numero;

function activarSonido() {
  if (!window.AudioContext) return;
  try {
    sonido ??= new AudioContext();
    sonido.resume().catch(() => {});
  } catch { /* El aviso visual sigue disponible. */ }
}

async function avisarListo(mensaje) {
  document.title = "¡Pedido #" + numero + " listo! · Parque Safari";
  panel.scrollIntoView({ block: "nearest" });
  if (!activado) return;
  navigator.vibrate?.([180, 80, 180]);
  if (sonido?.state === "running") {
    for (const [i, frecuencia] of [659, 880, 988].entries()) {
      const nota = sonido.createOscillator();
      const volumen = sonido.createGain();
      const inicio = sonido.currentTime + i * 0.16;
      nota.frequency.value = frecuencia;
      volumen.gain.setValueAtTime(0.12, inicio);
      volumen.gain.exponentialRampToValueAtTime(0.001, inicio + 0.32);
      nota.connect(volumen).connect(sonido.destination);
      nota.start(inicio);
      nota.stop(inicio + 0.33);
    }
  }
  // Si la pestaña detectó el cambio antes que Web Push, usa la misma etiqueta.
  if (!registroWorker || Notification.permission !== "granted") return;
  const tag = "safari-pedido-" + numero;
  if ((await registroWorker.getNotifications({ tag })).length) return;
  await registroWorker.showNotification("Tu pedido #" + numero + " está listo", {
    body: mensaje, tag, data: { ruta: location.pathname },
  });
}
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
  if (estado === "listo") avisarListo(mensaje).catch(() => {});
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
  const registro = compatible && seguimiento.dataset.clave ? navigator.serviceWorker.register(seguimiento.dataset.worker)
    .then(() => navigator.serviceWorker.ready).catch(() => null) : null;

  formulario.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    if (boton.disabled) return;
    boton.disabled = true;
    activado = true;
    activarSonido();
    const local = "Aviso en esta página activado. Déjala abierta y visible.";
    feedback.textContent = local;
    try {
      if (!compatible) {
        feedback.textContent = local + " Para avisos en segundo plano, prueba Chrome en Android.";
        return;
      }
      if (!seguimiento.dataset.clave) {
        feedback.textContent = local + " Los avisos en segundo plano no están configurados.";
        return;
      }
      if (await Notification.requestPermission() !== "granted") {
        feedback.textContent = local + " El navegador no tiene permiso para enviar notificaciones.";
        return;
      }
      registroWorker = await registro;
      if (!registroWorker) throw new Error("No se pudo registrar el servicio de avisos.");
      const clave = claveNavegador(seguimiento.dataset.clave);
      let suscripcion = await registroWorker.pushManager.getSubscription();
      if (suscripcion?.options.applicationServerKey &&
          new Uint8Array(suscripcion.options.applicationServerKey).join(",") !== clave.join(",")) {
        await suscripcion.unsubscribe();
        suscripcion = null;
      }
      suscripcion ??= await registroWorker.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: clave });
      const respuesta = await fetch(seguimiento.dataset.avisos, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": formulario.elements.csrfmiddlewaretoken.value },
        body: JSON.stringify(suscripcion.toJSON()),
      });
      const datos = await respuesta.json();
      if (!respuesta.ok) throw new Error(datos.error || "No se pudo registrar el dispositivo.");
      if (panel.dataset.situacion === "preparando") mostrarEstado(datos);
      feedback.textContent = "Aviso activado. Cocina te avisará cuando tu pedido esté listo.";
    } catch (error) {
      feedback.textContent = local + " " + (error.name === "Error" ? error.message : "Falló el aviso en segundo plano.");
      boton.textContent = "Reintentar notificaciones";
      boton.disabled = false;
    } finally {
      formulario.hidden = boton.disabled;
    }
  });
}
