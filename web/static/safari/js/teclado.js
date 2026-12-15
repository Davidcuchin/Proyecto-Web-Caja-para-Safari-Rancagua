import { icon } from "./icons.js";
import { abrirDialogo, cancelar, desdeDialogo, esc } from "./ui.js";

export const teclado = `
  <aside class="numerico" data-teclado aria-label="Teclado numérico">
    <h3>Teclado numérico</h3>
    <div class="numerico-grid">
      ${["7", "8", "9", "4", "5", "6", "1", "2", "3"].map((numero) =>
        `<button type="button" class="soft" data-tecla="${numero}">${numero}</button>`).join("")}
      <button type="button" class="soft numerico-funcion" data-tecla="limpiar">Limpiar</button>
      <button type="button" class="soft" data-tecla="0">0</button>
      <button type="button" class="soft numerico-funcion" data-tecla="borrar" aria-label="Borrar último dígito">⌫</button>
    </div>
  </aside>`;

export function conectarTeclado(root, campoActual, { conservarCeros = false } = {}) {
  const teclado = root.querySelector("[data-teclado]");
  teclado.addEventListener("pointerdown", (event) => {
    if (event.target.closest("[data-tecla]")) event.preventDefault();
  });
  teclado.addEventListener("click", (event) => {
    const tecla = event.target.closest("[data-tecla]")?.dataset.tecla;
    const campo = campoActual();
    if (!tecla || !campo || campo.disabled) return;
    const anterior = campo.value;
    if (tecla === "limpiar") campo.value = "";
    else if (tecla === "borrar") campo.value = anterior.slice(0, -1);
    else {
      const entrada = anterior + tecla;
      const siguiente = conservarCeros ? entrada : entrada.replace(/^0+(?=\d)/, "");
      if (!/^\d+$/.test(siguiente)) return;
      if (conservarCeros ? siguiente.length > campo.maxLength : Number(siguiente) > Number(campo.max)) return;
      campo.value = siguiente;
    }
    campo.dispatchEvent(new Event("input", { bubbles: true }));
  });
}

for (const destino of document.querySelectorAll("[data-teclado-codigo]")) {
  const codigo = destino.closest("form").elements.codigo;
  codigo.inputMode = "none";
  destino.innerHTML = teclado;
  conectarTeclado(destino, () => codigo, { conservarCeros: true });
}

export const botonNumerico = (etiqueta) =>
  `<button type="button" class="soft tecla-abrir" data-abrir-numero aria-label="Teclado para ${esc(etiqueta)}">${icon("teclado")}</button>`;

export function abrirNumero(etiqueta, campo, aplicar) {
  abrirDialogo(etiqueta, `<form class="paso-layout">
    <div class="paso-principal stack">
      <label>${esc(etiqueta)}<input type="number" name="valor" inputmode="none" min="${esc(campo.min)}"
        max="${esc(campo.max)}" step="1" value="${esc(campo.value)}" required autofocus></label>
      <div class="row actions">${cancelar}<button type="submit">Aplicar</button></div>
    </div>
    ${teclado}
  </form>`, (dialog) => {
    const input = dialog.querySelector('input[name="valor"]');
    conectarTeclado(dialog, () => input);
    desdeDialogo(dialog, () => {
      dialog.close();
      aplicar(input.valueAsNumber);
    });
  }, "dialogo-numero");
}

export function vincularCamposNumericos(root) {
  root.querySelectorAll("[data-abrir-numero]").forEach((boton) => boton.addEventListener("click", () => {
    const campo = boton.closest(".campo-numerico").querySelector('input[type="number"]');
    if (campo.disabled) return;
    const etiqueta = campo.getAttribute("aria-label") || campo.labels[0].textContent.trim();
    abrirNumero(etiqueta, campo, (valor) => {
      campo.value = valor;
      campo.dispatchEvent(new Event("input", { bubbles: true }));
    });
  }));
}
