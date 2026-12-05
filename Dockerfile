FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    git curl ca-certificates nodejs npm \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace
COPY pyproject.toml README.md run.py ./
COPY src ./src
COPY templates ./templates
COPY tests ./tests
COPY scripts ./scripts
COPY runs/demo ./runs/demo

RUN pip install --no-cache-dir -e ".[dev,harbor]"

CMD ["python", "run.py", "--offline", "--demo"]
