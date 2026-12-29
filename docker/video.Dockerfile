# HyperFrames: turns one HTML page into an MP4. It holds no keys and cannot reach the internet.
FROM node:24-bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends chromium ffmpeg && rm -rf /var/lib/apt/lists/*
WORKDIR /app
RUN npm init -y >/dev/null && npm install --no-audit --no-fund --ignore-scripts hyperframes@0.10.81
COPY docker/video.mjs ./
ENV HYPERFRAMES_BROWSER_PATH=/usr/bin/chromium HYPERFRAMES_NO_TELEMETRY=1 DO_NOT_TRACK=1 HOME=/tmp
USER node
CMD ["node", "video.mjs"]
