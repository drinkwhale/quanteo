# 대시보드 빌드 결과(/srv)를 담은 Caddy 이미지.
# HTTPS·비밀번호·프록시 설정(deploy/Caddyfile)은 docker-compose.prod.yml이 볼륨으로 주입한다.
FROM node:24-slim AS builder
WORKDIR /build
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

FROM caddy:2-alpine
COPY --from=builder /build/dist /srv
