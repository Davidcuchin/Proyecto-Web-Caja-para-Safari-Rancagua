export const roles = {
  cajero: "Cajero", mesero: "Mesero", chef: "Chef", admin: "Administrador",
};

export const tipos = {
  elaborado: "Elaborado", terminado: "Terminado", actividad: "Actividad",
};

export function destino(tipo) {
  return tipo === "elaborado" ? "Cocina" : "Barra";
}

export function diaChile(date = new Date()) {
  const parts = new Intl.DateTimeFormat("en-CA", { timeZone: "America/Santiago",
    year: "numeric", month: "2-digit", day: "2-digit" }).formatToParts(date);
  const get = (key) => parts.find((part) => part.type === key).value;
  return `${get("year")}-${get("month")}-${get("day")}`;
}
