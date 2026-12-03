# Use a lightweight Python image to stay under Render's 512MB RAM limit
FROM python:3.10.22-slim

# Set the working directory
WORKDIR /app

# Copy requirements first to leverage Docker cache
COPY requirements.txt .

# Install dependencies (no cache to save space)
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of your application files
COPY . .

# CRITICAL FIX: Build the ChromaDB database during the Docker build.
# This ensures the database is baked into the image and survives Render restarts.
RUN python ingest.py

# Expose the port
EXPOSE 8000

# Start the FastAPI server using Uvicorn
# Render provides the $PORT variable dynamically
CMD uvicorn api:app --host 0.0.0.0 --port ${PORT:-8000}