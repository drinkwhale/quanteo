# 서버 공개 배포 (HTTPS + 비밀번호)

`docker-compose.prod.yml`이 Caddy 컨테이너(`quanteo-web`)를 추가해 대시보드와 Control API를
HTTPS와 비밀번호 뒤에서 제공한다. Control API 자체에는 인증이 없으므로 8000 포트는
서버 내부(`127.0.0.1`)에서만 열린다.

## 준비

1. Docker, Docker Compose 2.24.4 이상 설치.
2. 저장소 루트에 `.env` 작성 (커밋 금지):

   ```bash
   COMPOSE_FILE=docker-compose.yml:docker-compose.prod.yml
   QUANTEO_HOME=/home/ec2-user/quanteo-home
   QUANTEO_DOMAIN=quanteo.example.com   # 도메인이 없으면 1-2-3-4.sslip.io (공인 IP)
   ```

3. 폴더를 먼저 만든다. 없으면 Docker가 root 소유로 만들어 쓰기 권한 오류가 난다
   (소유자 UID는 1000이어야 한다).

   ```bash
   mkdir -p ~/.quanteo /home/ec2-user/quanteo-home/{config,data,caddy}
   ```

   그다음 `$QUANTEO_HOME/config/quanteo.yaml`을 작성한다.
4. `$QUANTEO_HOME/caddy/auth.caddy` 작성. 해시는
   `docker run --rm -it caddy:2-alpine caddy hash-password`로 만든다.

   ```
   basic_auth {
     quanteo <bcrypt 해시>
   }
   ```

5. 방화벽(AWS 보안그룹)에서 80, 443 허용. 8000은 열지 않는다.

## 운영

```bash
docker compose up -d --build            # 배포·코드 변경 반영
docker compose ps                       # 상태
docker compose logs -f quanteo-core     # 로그
docker compose restart quanteo-core     # quanteo.yaml 변경 반영
docker compose restart quanteo-web      # 비밀번호 변경 반영
docker compose down                     # 중지
```

공인 IP가 바뀌면 `sslip.io` 주소도 바뀐다. AWS Elastic IP로 고정하거나 `.env`의
`QUANTEO_DOMAIN`을 고친 뒤 `docker compose up -d`를 실행한다.

자동매매는 기본으로 꺼져 있다(`--with-trading` 미포함). 단, 대시보드의 주문 취소·정정은
실제 계좌에 적용된다.
