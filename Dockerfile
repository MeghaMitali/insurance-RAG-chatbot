FROM node:24-bookworm-slim AS frontend
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/index.html frontend/vite.config.js ./
COPY frontend/src/ ./src/
RUN VITE_API_BASE_URL= npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 HF_HOME=/app/model-cache
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch \
    && pip install --no-cache-dir -r requirements.txt
COPY backend/src/*.py ./src/
COPY backend/src/RAG/*.py ./src/RAG/
COPY backend/documents/ ./documents/
COPY --from=frontend /app/dist ./dist
RUN useradd --create-home --uid 10001 appuser \
    && install -d -o appuser -g appuser /app/model-cache
USER appuser
EXPOSE 8000
CMD ["uvicorn", "main:app", "--app-dir", "src", "--host", "0.0.0.0", "--port", "8000"]
