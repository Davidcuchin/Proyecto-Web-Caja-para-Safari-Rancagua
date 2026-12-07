const paths = {
 venta:'<path d="M6 7h12l1.3 13H4.7L6 7Z"/><path d="M9 8V6a3 3 0 0 1 6 0v2"/>',
 mesas:'<rect x="5" y="8" width="14" height="7" rx="1.6"/><path d="M7 15v5m10-5v5M4 5v3m16-3v3M4 18h3m10 0h3"/>',
 entregas:'<path d="m12 3 9 5-9 5-9-5 9-5Z"/><path d="M3 8v9l9 5 9-5V8M12 13v9M7.5 5.5l9 5"/>',
 caja:'<path d="M7 9V3h10v6"/><rect x="3" y="9" width="18" height="12" rx="2"/><path d="M7 16h10M10 6h4M7 12h.01m4 0h.01m4 0h.01m3 0h.01"/>',
 perfil:'<circle cx="12" cy="8" r="4"/><path d="M4 21v-2a8 8 0 0 1 16 0v2"/>',
 cocina:'<path d="M7 14a4 4 0 1 1 .5-8A5 5 0 0 1 17 6a4 4 0 1 1 0 8v7H7v-7Z"/><path d="M7 17h10M10 13v3m4-3v3"/>',
 administracion:'<path d="M4 6h16M4 12h16M4 18h16"/><circle cx="8" cy="6" r="2" fill="currentColor" stroke="none"/><circle cx="16" cy="12" r="2" fill="currentColor" stroke="none"/><circle cx="10" cy="18" r="2" fill="currentColor" stroke="none"/>',
 reportes:'<path d="M4 3v18h17M8 16v-5m5 5V7m5 9v-3"/>',
 autorizaciones:'<path d="M12 2 21 6v6c0 5-9 10-9 10S3 17 3 12V6l9-4Z"/><path d="m8 12 3 3 5-6"/>',
 close:'<path d="m6 6 12 12M18 6 6 18"/>',
 plus:'<path d="M12 5v14M5 12h14"/>',minus:'<path d="M5 12h14"/>',
 search:'<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 4 4"/>',
 filter:'<path d="M4 5h16l-6 7v6l-4 2v-8L4 5Z"/>',
 check:'<path d="m5 12 4 4L19 6"/>',
 tag:'<path d="M3 3h8l10 10-8 8L3 11V3Z"/><circle cx="7.5" cy="7.5" r="1"/>',
 trash:'<path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7"/>',
 arrow:'<path d="M5 12h14m-6-6 6 6-6 6"/>',
 box:'<path d="m12 3 9 5-9 5-9-5 9-5Z"/><path d="M3 8v9l9 5 9-5V8M12 13v9"/>',
 mapa:'<path d="m3 6 6-3 6 3v14l-6-3-6 3V6Zm6-3v14m6 3 6-3v-6"/><path d="M22 6c0 2-2.5 4-3 4s-3-2-3-4a3 3 0 0 1 6 0Z"/><path d="M19 6h.01"/>',
 teclado:'<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 8h.01m5 0h.01m5 0h.01M7 12h.01m5 0h.01m5 0h.01M7 16h.01M12 16h5"/>',
 tarjeta:'<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 10h18m-14 5h3"/>'
};

export function icon(name) {
  return `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths[name] ?? ""}</svg>`;
}
