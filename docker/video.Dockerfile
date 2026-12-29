# HyperFrames makes the slides and videos, and Kokoro speaks. This part holds no keys and cannot reach the internet.
FROM node:24-bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends chromium ffmpeg python3 python3-venv curl ca-certificates \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
RUN npm init -y >/dev/null && npm install --no-audit --no-fund --ignore-scripts hyperframes@0.10.81
RUN python3 -m venv /opt/voice && /opt/voice/bin/pip install --no-cache-dir -q kokoro-onnx==0.7.0 soundfile==0.14.0
# The voice model, about 350 MB, checked against its known fingerprint.
RUN mkdir models && cd models && for f in kokoro-v1.0.onnx voices-v1.0.bin; do \
      curl -fsSLO --retry 3 "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/$f"; done \
 && printf '%s  %s\n' \
      7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5 kokoro-v1.0.onnx \
      bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d voices-v1.0.bin | sha256sum -c -
COPY docker/video.mjs docker/sound.py ./
RUN mkdir beds && /opt/voice/bin/python sound.py beds beds
ENV HYPERFRAMES_BROWSER_PATH=/usr/bin/chromium HYPERFRAMES_NO_TELEMETRY=1 DO_NOT_TRACK=1 HOME=/tmp
USER node
CMD ["node", "video.mjs"]
