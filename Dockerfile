# Use slim python image
FROM python:3.11-slim

# Set working directory inside the container
WORKDIR /app

# Copy and install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the entire app
COPY app/ ./app/
COPY .env .

# Expose the default Cloud Run port
EXPOSE 8080

# Run FastAPI with uvicorn (entrypoint)
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "$PORT"]
