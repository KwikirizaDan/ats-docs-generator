FROM node:22-bookworm-slim AS base
ENV NEXT_TELEMETRY_DISABLED=1 \
    NODE_ENV=production \
    npm_config_allowscripts=true \
    APP_BROWSER_PATH=/usr/bin/chromium
RUN apt-get update \
  && apt-get install -y --no-install-recommends chromium ca-certificates fonts-liberation \
  && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY package.json package-lock.json ./
# The build needs devDependencies, which NODE_ENV=production would skip.
RUN npm ci --include=dev

COPY . .
RUN npm run build

ENV PORT=3000
EXPOSE 3000
VOLUME ["/app/data"]
CMD ["npm", "run", "start"]