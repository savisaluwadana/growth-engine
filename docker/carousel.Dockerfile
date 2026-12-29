# Open Carrusel, unchanged, at one fixed version. It turns slides into pictures and has an editor.
FROM node:22-bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates chromium fonts-inter && rm -rf /var/lib/apt/lists/*
WORKDIR /app
ARG COMMIT=ee3c13719b0668f3cdad8eaa4979a0050a80a2a6
ENV PUPPETEER_SKIP_DOWNLOAD=1 PUPPETEER_EXECUTABLE_PATH=/usr/bin/chromium NEXT_TELEMETRY_DISABLED=1 HOME=/tmp
RUN git init -q . && git fetch -q --depth 1 https://github.com/Hainrixz/open-carrusel "$COMMIT" && git checkout -q FETCH_HEAD \
 && npm ci --no-audit --no-fund && OC_SETUP_NO_DEV=1 npm run setup && npm run build && chown -R node:node data public .next
USER node
CMD ["npx", "next", "start", "-H", "0.0.0.0", "-p", "3000"]
