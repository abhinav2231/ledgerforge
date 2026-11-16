FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app

# Install system dependencies for PostgreSQL driver
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copy only application code, migrations, seed scripts, and CSV seed dataset (never .env or secrets)
COPY app ./app
COPY alembic ./alembic
COPY alembic.ini pyproject.toml README.md ./
COPY scripts ./scripts
COPY data ./data
COPY tests ./tests
COPY 04_Validation_Vault ./04_Validation_Vault

EXPOSE 8000

# Initialize schema, seed initial dataset, and start versioned FastAPI server
CMD ["sh", "-c", "python -c 'from app.database import Base, engine; import app.models; Base.metadata.create_all(bind=engine)' && python -m scripts.seed_loader && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
