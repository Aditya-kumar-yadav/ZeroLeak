FROM node:20-slim
RUN apt-get update && apt-get install -y --no-install-recommends git python3 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
RUN git init -q /app && cd /app && git remote add origin C:\Users\bitd\Downloads\coding-task-factory\runs\demo\ts_fixture_repo \
    && git fetch --depth 1 origin 7280b0e50c6a1868c3d62220c9ff39452c124997 && git checkout -q FETCH_HEAD \
    && git reflog expire --expire=now --all && git gc --prune=now -q
RUN npm ci --silent || npm install --silent
