FROM python:3.11-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the app
COPY . .

# Build the database during deployment so it's ready instantly
RUN python ingest.py

# Expose port (Render dynamically assigns PORT, we default to 8000)
EXPOSE 8000

# Start the FastAPI server
CMD ["sh", "-c", "uvicorn api:app --host 0.0.0.0 --port ${PORT:-8000}"]