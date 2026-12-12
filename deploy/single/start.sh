#!/bin/sh
# Boot order: Postgres (local socket + 127.0.0.1) -> Medusa (127.0.0.1:9000, never exposed) -> WorstCart on $PORT.
set -e
PGBIN=$(ls -d /usr/lib/postgresql/*/bin | head -1)
SECRETS=/data/secrets.env
if [ ! -f "$SECRETS" ]; then
  umask 077
  printf 'PGPASS=%s\nJWT_SECRET=%s\nCOOKIE_SECRET=%s\n' "$(openssl rand -hex 16)" "$(openssl rand -hex 32)" "$(openssl rand -hex 32)" > "$SECRETS"
fi
. "$SECRETS"
if [ ! -s "$PGDATA/PG_VERSION" ]; then
  mkdir -p "$PGDATA"; echo "$PGPASS" > /data/.pgpw
  "$PGBIN/initdb" -D "$PGDATA" -U medusa --pwfile=/data/.pgpw --auth=scram-sha-256 >/dev/null
  rm -f /data/.pgpw
fi
"$PGBIN/pg_ctl" -D "$PGDATA" -o "-c listen_addresses=127.0.0.1 -c unix_socket_directories=/tmp" -l /data/pg.log -w start >/dev/null
PGPASSWORD="$PGPASS" psql -h 127.0.0.1 -U medusa -d postgres -tc "SELECT 1 FROM pg_database WHERE datname='medusa'" | grep -q 1 \
  || PGPASSWORD="$PGPASS" psql -h 127.0.0.1 -U medusa -d postgres -c "CREATE DATABASE medusa" >/dev/null

export NODE_ENV=production DATABASE_URL="postgres://medusa:$PGPASS@127.0.0.1:5432/medusa?sslmode=disable" \
  JWT_SECRET COOKIE_SECRET STORE_CORS="http://localhost:$PORT" ADMIN_CORS=http://127.0.0.1:9000 AUTH_CORS=http://127.0.0.1:9000 HOST=127.0.0.1
cd /srv/medusa/.medusa/server
npx medusa db:migrate >/data/medusa-setup.log 2>&1
if [ ! -f "$WORSTCART_STORE_FILE" ]; then
  npx medusa exec ./src/scripts/seed-worstcart.js >>/data/medusa-setup.log 2>&1
  PW="$(openssl rand -hex 24)"
  npx medusa user -e admin@worstcart.local -p "$PW" >/dev/null 2>&1
  python3 -I -c 'import json,sys; p=sys.argv[1]; d=json.load(open(p)); d["admin_email"]="admin@worstcart.local"; d["admin_password"]=sys.argv[2]; json.dump(d,open(p,"w"))' "$WORSTCART_STORE_FILE" "$PW"
  chmod 600 "$WORSTCART_STORE_FILE"
fi
PORT=9000 npx medusa start >/data/medusa.log 2>&1 &
i=0; until node -e "fetch('http://127.0.0.1:9000/health').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"; do
  i=$((i+1)); [ $i -gt 120 ] && { echo "Medusa did not start"; tail -30 /data/medusa.log; exit 1; }; sleep 1; done
echo "Medusa referee ready; starting WorstCart on :$PORT"
cd /srv/app
exec /srv/venv/bin/uvicorn worstcart.app:app --host 0.0.0.0 --port "$PORT" --workers 1
