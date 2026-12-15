#!/bin/zsh
set -eu
cd "${0:A:h}"
url='http://127.0.0.1:8011/terminal/'
if /usr/bin/curl --noproxy '*' -fsS --max-time 2 "$url" 2>/dev/null | /usr/bin/grep -q 'terminal-kiosco'; then
  /usr/bin/open "$url"
  exit 0
fi
export SAFARI_TERMINAL_DEMO=1 SAFARI_PRODUCTION=0 VERCEL=0
if [[ -f .venv/safari-terminal-demo.key ]]; then
  SAFARI_MFA_KEY="$(<.venv/safari-terminal-demo.key)"
  export SAFARI_MFA_KEY
fi
if [[ ! -x .venv/bin/python || ! -f db-demo-tarjetas.sqlite3 ]]; then
  print -u2 "Prepara la demostración local siguiendo los pasos del README antes de abrirla."
  exit 1
fi
(
  for intento in {1..40}; do
    if /usr/bin/curl --noproxy '*' -fsS --max-time 1 "$url" 2>/dev/null | /usr/bin/grep -q 'terminal-kiosco'; then
      /usr/bin/open "$url"
      break
    fi
    sleep .25
  done
) &
print "Demo de Parque Safari. Mantén esta ventana abierta mientras usas el punto de venta."
exec .venv/bin/python manage.py runserver 127.0.0.1:8011 --noreload
