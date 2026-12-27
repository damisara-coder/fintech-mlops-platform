FROM node:20-alpine AS build
WORKDIR /app
COPY package*.json ./
# Réseau instable : plusieurs tentatives, délais longs, et cache npm conservé entre deux builds
# (un build relancé après une coupure repart de ce qui est déjà téléchargé).
RUN --mount=type=cache,target=/root/.npm \
    npm config set fetch-retries 6 \
 && npm config set fetch-retry-mintimeout 20000 \
 && npm config set fetch-retry-maxtimeout 120000 \
 && npm config set fetch-timeout 300000 \
 && npm install --no-audit --no-fund
COPY . .
ARG VITE_API_URL=http://localhost:8080
ARG VITE_WS_URL=ws://localhost:8080/ws/tx
ARG VITE_USE_MOCKS=false
ARG VITE_GRAFANA_URL=http://localhost:3000
ENV VITE_API_URL=$VITE_API_URL
ENV VITE_WS_URL=$VITE_WS_URL
ENV VITE_USE_MOCKS=$VITE_USE_MOCKS
ENV VITE_GRAFANA_URL=$VITE_GRAFANA_URL
RUN npm run build

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=3s CMD wget -q -O /dev/null http://127.0.0.1/healthz || exit 1
