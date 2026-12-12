#!/bin/sh
# Migrate; on first boot seed the synthetic store and create a random-password admin (stored only in the shared volume).
set -e
cd /srv/medusa/.medusa/server
npx medusa db:migrate
STORE="${WORSTCART_STORE_FILE:-/shared/store.json}"
if [ ! -f "$STORE" ]; then
  npx medusa exec ./src/scripts/seed-worstcart.js
  PW="$(openssl rand -hex 24)"
  npx medusa user -e admin@worstcart.local -p "$PW" >/dev/null
  python3 -I -c 'import json,sys; p=sys.argv[1]; d=json.load(open(p)); d["admin_email"]="admin@worstcart.local"; d["admin_password"]=sys.argv[2]; json.dump(d,open(p,"w"))' "$STORE" "$PW"
fi
exec npx medusa start
