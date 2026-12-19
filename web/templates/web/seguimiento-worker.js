{% load static %}
self.addEventListener("install", (evento) => evento.waitUntil(self.skipWaiting()));
self.addEventListener("activate", (evento) => evento.waitUntil(self.clients.claim()));

self.addEventListener("push", (evento) => {
  const aviso = evento.data.json();
  evento.waitUntil(self.registration.showNotification(aviso.titulo, {
    body: aviso.cuerpo,
    icon: "{% static 'safari/img/logo-safari.png' %}",
    tag: "safari-pedido-" + aviso.pedido,
    data: { ruta: aviso.ruta },
  }));
});

self.addEventListener("notificationclick", (evento) => {
  evento.notification.close();
  const url = new URL(evento.notification.data.ruta, self.location.origin);
  if (url.origin !== self.location.origin || !url.pathname.startsWith("/pedido/")) return;
  evento.waitUntil((async () => {
    const ventanas = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
    const abierta = ventanas.find((ventana) => ventana.url === url.href);
    if (abierta) return abierta.focus();
    return self.clients.openWindow(url.href);
  })());
});
