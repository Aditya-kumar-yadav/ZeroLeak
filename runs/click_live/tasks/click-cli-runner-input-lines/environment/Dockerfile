FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
WORKDIR /app
RUN git init -q /app && cd /app && git remote add origin https://github.com/pallets/click.git \
    && git fetch --depth 1 origin 874ca2bc1c30d93a4ac6e36a15ed685eafe89097 && git checkout -q FETCH_HEAD \
    && git reflog expire --expire=now --all && git gc --prune=now -q
RUN pip install --no-cache-dir -e . pytest==8.3.5
ENV PYTHONDONTWRITEBYTECODE=1
