# 대시보드 정적 빌드 + Caddy(HTTPS·비밀번호·리버스 프록시)
FROM node:24-slim AS builder
WORKDIR /build
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

FROM caddy:2-alpine
COPY --from=builder /build/dist /srv
