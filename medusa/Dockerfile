# Medusa 2.23.2 referee store (synthetic catalog). Admin API stays on the private compose network.
FROM node:22-bookworm-slim
WORKDIR /srv/medusa
ENV DISABLE_MEDUSA_ADMIN=true MEDUSA_DISABLE_TELEMETRY=true
RUN apt-get update && apt-get install -y --no-install-recommends openssl python3 && rm -rf /var/lib/apt/lists/*
COPY package.json yarn.lock .yarnrc.yml* ./
COPY .yarn ./.yarn
RUN node .yarn/releases/yarn-4.12.0.cjs install --immutable
COPY . .
RUN npx medusa build && ln -s /srv/medusa/node_modules .medusa/server/node_modules
COPY docker-entrypoint.sh /usr/local/bin/worstcart-medusa
RUN chmod +x /usr/local/bin/worstcart-medusa
EXPOSE 9000
CMD ["worstcart-medusa"]
