#!/usr/bin/env bash
# 공개 배포 구성 점검: 비밀번호 없이 열리는 경로와 외부에 노출된 API 포트가 없는지 확인한다.
# 임시 컨테이너만 사용하며 운영 중인 서비스는 건드리지 않는다.
# 사전 조건: docker build -t quanteo-web:latest dashboard
set -euo pipefail
cd "$(dirname "$0")/.."

tmp=$(mktemp -d)
name="quanteo-web-check-$$"
trap 'docker rm -f "$name" >/dev/null 2>&1 || true; rm -rf "$tmp"' EXIT
chmod 755 "$tmp"
failed=0

start() {
  docker rm -f "$name" >/dev/null 2>&1 || true
  docker run -d --name "$name" -p 127.0.0.1::8080 -e QUANTEO_DOMAIN=:8080 \
    -v "$PWD/deploy/Caddyfile:/etc/caddy/Caddyfile:ro" \
    -v "$tmp:/etc/caddy/secrets:ro" quanteo-web:latest >/dev/null
  base="http://$(docker port "$name" 8080/tcp | head -1)"
  for _ in $(seq 30); do
    curl -s -o /dev/null -m 2 "$base/" && return
    sleep 0.5
  done
  docker logs "$name"
  echo "FAIL Caddy가 시작되지 않음"
  exit 1
}

expect() { # 기대코드 설명 curl인자...
  local want=$1 label=$2 got
  shift 2
  got=$(curl -s -o /dev/null -m 10 -w '%{http_code}' "$@" || true)
  if [ "$got" = "$want" ]; then echo "ok   $label ($got)"; else
    echo "FAIL $label: 기대 $want, 실제 $got"
    failed=1
  fi
}

: >"$tmp/users.caddy"
start
for path in / /assets/x.js /api/status /api/control/kill /stream; do
  expect 401 "사용자 파일이 비었을 때 $path" "$base$path"
done

hash=$(docker run --rm quanteo-web:latest caddy hash-password --plaintext check-only)
echo "tester $hash" >"$tmp/users.caddy"
start
for path in / /assets/x.js /api/status /api/control/kill /stream; do
  expect 401 "비밀번호 없음 $path" "$base$path"
done
expect 401 "틀린 비밀번호" -u tester:wrong "$base/"
expect 200 "로그인" -u tester:check-only "$base/"
expect 404 "없는 빌드 파일" -u tester:check-only "$base/assets/x.js"
expect 403 "다른 출처의 요청" -u tester:check-only -H "Origin: https://evil.example" "$base/api/status"

ports() { # compose 파일 인자... → quanteo-core가 여는 호스트 주소 목록
  COMPOSE_FILE='' QUANTEO_HOME=/tmp/q QUANTEO_DOMAIN=ci.example.com \
    docker compose "$@" config --format json |
    python3 -c 'import json,sys; print([p.get("host_ip","0.0.0.0") for p in json.load(sys.stdin)["services"]["quanteo-core"].get("ports") or []])'
}
check_ports() { # 기대값 설명 compose인자...
  local want=$1 label=$2 got
  shift 2
  got=$(ports "$@")
  if [ "$got" = "$want" ]; then echo "ok   $label $got"; else
    echo "FAIL $label: 기대 $want, 실제 $got"
    failed=1
  fi
}
check_ports "['127.0.0.1']" "기본 구성의 API 포트" -f docker-compose.yml
check_ports "[]" "공개 배포의 API 포트" -f docker-compose.yml -f docker-compose.prod.yml

exit "$failed"
