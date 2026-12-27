FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/

EXPOSE 8080
ENV PORT=8080
# Bind to the port the platform assigns (Render sets PORT, default 10000);
# fall back to 8080 for local docker runs.
CMD ["sh", "-c", "uvicorn app.main:app --host=0.0.0.0 --port=${PORT:-8080}"]
