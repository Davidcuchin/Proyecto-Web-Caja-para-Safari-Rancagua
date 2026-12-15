const formulario = document.querySelector("[data-tarjetas]");
if (formulario) iniciarBaraja(formulario);

function iniciarBaraja(formulario) {
  const escena = formulario.querySelector("[data-escena]");
  const tarjetas = Array.from(escena.querySelectorAll("button[name=cuenta]"));
  const controles = formulario.querySelector("[data-controles]");
  const anterior = controles.querySelector("[data-anterior]");
  const siguiente = controles.querySelector("[data-siguiente]");
  const pasar = controles.querySelector("[data-pasar]");
  const anuncio = controles.querySelector("[data-anuncio]");
  const indice = controles.querySelector("[data-indice]");
  const lector = document.querySelector("[data-lector]");
  const lectura = document.querySelector("[data-lectura]");
  const reducido = matchMedia("(prefers-reduced-motion: reduce)");
  let actual = 0;
  let moviendo = false;
  let pendiente = 0;
  let leyendo = false;
  let envioListo = false;
  let arrastre;
  let ultimoGesto = -Infinity;

  function mostrar() {
    const frente = tarjetas[actual];
    tarjetas.forEach((tarjeta, i) => {
      const nivel = (i - actual + tarjetas.length) % tarjetas.length;
      tarjeta.dataset.nivel = Math.min(nivel, 3);
      tarjeta.inert = nivel !== 0;
      tarjeta.tabIndex = nivel === 0 ? 0 : -1;
      tarjeta.setAttribute("aria-hidden", String(nivel !== 0));
    });
    indice.textContent = String(actual + 1).padStart(2, "0");
    anuncio.textContent = `${frente.dataset.nombre}, ${frente.dataset.rol}. Tarjeta ${actual + 1} de ${tarjetas.length}.`;
    escena.style.setProperty("--halo", getComputedStyle(frente).getPropertyValue("--brillo"));
  }

  async function cambiar(sentido) {
    if (leyendo || tarjetas.length < 2) return;
    if (moviendo) {
      pendiente = sentido;
      return;
    }
    moviendo = true;
    const previa = tarjetas[actual];
    const enfocar = previa === document.activeElement;
    actual = (actual + sentido + tarjetas.length) % tarjetas.length;
    const frente = tarjetas[actual];
    const movil = sentido > 0 ? previa : frente;
    mostrar();
    if (enfocar) frente.focus({ preventScroll: true });
    if (!reducido.matches && movil.animate) {
      // La carta sale por delante mientras las dos de atrás se enderezan.
      const pasos = [
        { transform: "none", opacity: 1, offset: 0 },
        { transform: "translate(5%, 12%) rotate(6deg) scale(1.025)", opacity: 1, offset: .36 },
        { transform: "translate(8%, 44%) rotate(13deg) scale(.93)", opacity: 0, offset: 1 },
      ];
      movil.style.zIndex = "6";
      const giro = movil.animate(pasos, {
        duration: 490, easing: "cubic-bezier(.32,.01,.25,1)", direction: sentido > 0 ? "normal" : "reverse",
      });
      try { await giro.finished; } catch { /* La navegación puede cancelar la animación. */ }
      movil.style.removeProperty("z-index");
    }
    moviendo = false;
    if (pendiente) {
      const direccion = pendiente;
      pendiente = 0;
      cambiar(direccion);
    }
  }

  mostrar();
  formulario.classList.add("mejorado");
  controles.hidden = false;
  anterior.disabled = siguiente.disabled = tarjetas.length < 2;
  anterior.addEventListener("click", () => cambiar(-1));
  siguiente.addEventListener("click", () => cambiar(1));
  pasar.addEventListener("click", () => formulario.requestSubmit(tarjetas[actual]));
  document.addEventListener("keydown", (evento) => {
    if (evento.altKey || evento.ctrlKey || evento.metaKey) return;
    if (evento.key === "ArrowLeft" || evento.key === "ArrowRight") {
      evento.preventDefault();
      cambiar(evento.key === "ArrowLeft" ? -1 : 1);
    }
  });

  escena.addEventListener("pointerdown", (evento) => {
    if (evento.isPrimary && evento.button === 0) arrastre = { x: evento.clientX, y: evento.clientY };
  });
  escena.addEventListener("pointercancel", () => { arrastre = null; });
  escena.addEventListener("pointerup", (evento) => {
    if (!arrastre) return;
    const dx = evento.clientX - arrastre.x;
    const dy = evento.clientY - arrastre.y;
    arrastre = null;
    if (Math.abs(dx) >= 38 && Math.abs(dx) > Math.abs(dy) * 1.25) {
      ultimoGesto = performance.now();
      cambiar(dx < 0 ? 1 : -1);
    }
  });
  escena.addEventListener("click", (evento) => {
    if (performance.now() - ultimoGesto < 350) evento.preventDefault();
  }, true);

  formulario.addEventListener("submit", async (evento) => {
    if (envioListo) return;
    evento.preventDefault();
    const tarjeta = evento.submitter;
    if (leyendo || moviendo || tarjeta !== tarjetas[actual]) return;
    leyendo = true;
    formulario.setAttribute("aria-busy", "true");
    lectura.textContent = "Leyendo credencial…";
    lector.classList.add("esta-leyendo");
    if (!reducido.matches && tarjeta.animate) await acercarAlLector(tarjeta, lector);
    // El envío nativo conserva el botón elegido como único valor de cuenta.
    envioListo = true;
    formulario.requestSubmit(tarjeta);
  });

  window.addEventListener("pageshow", (evento) => {
    if (evento.persisted) location.replace(formulario.dataset.espera);
  });
}

async function acercarAlLector(tarjeta, lector) {
  const origen = tarjeta.getBoundingClientRect();
  const destino = lector.getBoundingClientRect();
  const x = destino.left + destino.width / 2 - origen.left - origen.width / 2;
  const y = destino.top + destino.height / 2 - origen.top - origen.height / 2;
  const copia = tarjeta.cloneNode(true);
  copia.removeAttribute("data-nivel");
  copia.classList.add("tarjeta-en-vuelo");
  copia.inert = true;
  copia.setAttribute("aria-hidden", "true");
  Object.assign(copia.style, {
    top: origen.top + "px", left: origen.left + "px", width: origen.width + "px", height: origen.height + "px",
  });
  document.body.append(copia);
  tarjeta.style.visibility = "hidden";
  try {
    await copia.animate([
      { transform: "none" },
      { transform: `translate(${x * .10}px, ${y * .12 - 22}px) rotate(-7deg) scale(1.035)`, offset: .19 },
      { transform: `translate(${x}px, ${y - 8}px) rotate(-13deg) scale(.38)`, offset: .78 },
      { transform: `translate(${x}px, ${y}px) rotate(-6deg) scale(.33)`, opacity: .2 },
    ], { duration: 740, easing: "cubic-bezier(.35,.01,.22,1)", fill: "both" }).finished;
  } catch { /* El acceso también funciona si el navegador cancela el efecto. */ }
  finally { copia.remove(); }
}
