# ── Stage 1: build the React bundle with Vite ────────────────────────────
FROM node:20-alpine AS builder
WORKDIR /build

COPY frontend/widget/package.json frontend/widget/package.json
RUN cd frontend/widget && npm install --no-audit --no-fund

COPY frontend/widget ./frontend/widget
RUN cd frontend/widget && npm run build

# ── Stage 2: serve via nginx ──────────────────────────────────────────────
FROM nginx:1.27-alpine
COPY --from=builder /build/frontend/widget/public /usr/share/nginx/html
COPY frontend/widget/nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 8080
CMD ["nginx", "-g", "daemon off;"]
