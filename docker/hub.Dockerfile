# The hub: tools for Nod, news from Sellbird, and the picture and video jobs.
FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY growth growth
COPY web web
COPY ge.py ./
# The same fixed last30days version that "ge.py research" uses.
RUN python -c "from growth import research; research.install_tool()" \
 && git config --system --add safe.directory '*' && mkdir -p .tools/last30days-home && chmod 777 .tools/last30days-home
RUN mkdir /data && chmod 777 /data
ENV HOME=/tmp PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
CMD ["python", "ge.py", "hub", "--host", "0.0.0.0"]
