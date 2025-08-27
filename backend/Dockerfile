# Backend Dockerfile - Lightweight FastAPI API
FROM python:3.11-slim

WORKDIR /app

# Copy requirements and install Python dependencies
COPY requirements-api.txt .
RUN pip install --no-cache-dir -r requirements-api.txt

# Copy backend source code
COPY main.py .

# Create data directory for SQLite database volume
RUN mkdir -p /app/data

# Set environment variables
ENV DB_PATH=/app/data/airbnb_data.db
ENV PYTHONUNBUFFERED=1

# Expose port
EXPOSE 8000

# Run the FastAPI application
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]