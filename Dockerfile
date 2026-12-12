FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Vue 全量构建（含模板编译器）已随仓库位于 static/assets/vendor，构建期无需外网下载。
COPY . .
ENV WALSEG_DB=/data/walseg.sqlite
ENV WALSEG_FIXTURES=/app/fixtures
ENV PYTHONPATH=/app/backend
EXPOSE 15411
HEALTHCHECK --interval=15s --timeout=5s --retries=5 \
  CMD curl -fsS http://127.0.0.1:15411/api/health || exit 1
CMD ["uvicorn", "walseg.app:app", "--host", "0.0.0.0", "--port", "15411"]
