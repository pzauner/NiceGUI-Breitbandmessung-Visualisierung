FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y \
    build-essential \
    libfreetype6-dev \
    libpng-dev \
    libjpeg-dev \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml uv.lock /app/

RUN pip install --no-cache-dir uv && \
    uv sync --frozen --no-dev --no-install-project

COPY README.md /app/
COPY main.py measurements.py reports.py rendering.py /app/
COPY config.yaml /app/

ENV PATH="/app/.venv/bin:$PATH"

EXPOSE 9191

CMD ["python", "main.py"]

