export async function simularCajon(motivo) {
  const dialogo = document.getElementById("cajon-simulado");
  if (!dialogo || dialogo.open) return;
  dialogo.querySelector("[data-motivo-cajon]").textContent = motivo;
  dialogo.showModal();
  await new Promise((resolver) => {
    const tiempo = window.setTimeout(() => dialogo.close(), 1250);
    dialogo.addEventListener("close", () => {
      window.clearTimeout(tiempo);
      resolver();
    }, { once: true });
  });
}
