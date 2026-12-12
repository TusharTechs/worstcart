# WorstCart all-in-one image: Postgres + Medusa 2.23.2 referee (private, localhost only) + WorstCart app.
# Runs on any single-container host (Hugging Face Spaces, Render, Fly, a VM). Serves on $PORT (default 7860).
FROM node:22-bookworm-slim
ENV DEBIAN_FRONTEND=noninteractive DISABLE_MEDUSA_ADMIN=true MEDUSA_DISABLE_TELEMETRY=true \
    PORT=7860 PGDATA=/data/pg WORSTCART_STORE_FILE=/data/store.json MEDUSA_URL=http://127.0.0.1:9000 WORSTCART_RECEIPT_KEY_FILE=/data/receipt-key.pem
RUN apt-get update && apt-get install -y --no-install-recommends postgresql postgresql-contrib python3 python3-venv openssl ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /srv/medusa
COPY medusa/package.json medusa/yarn.lock medusa/.yarnrc.yml ./
COPY medusa/.yarn ./.yarn
RUN node .yarn/releases/yarn-4.12.0.cjs install --immutable
COPY medusa/ ./
RUN npx medusa build && ln -s /srv/medusa/node_modules .medusa/server/node_modules
WORKDIR /srv/app
RUN python3 -m venv /srv/venv && /srv/venv/bin/pip install --no-cache-dir "httpx>=0.27" "fastapi>=0.110" "uvicorn[standard]>=0.29" "pydantic>=2.7" "anthropic>=0.40" "mcp==2.3.0" "cryptography>=51"
COPY worstcart ./worstcart
COPY results ./results
COPY study/agent_demo ./study/agent_demo
COPY deploy/single/start.sh /usr/local/bin/worstcart-start
RUN chmod +x /usr/local/bin/worstcart-start && mkdir -p /data && chown -R node:node /data /srv
USER node
EXPOSE 7860
CMD ["worstcart-start"]
