# 서버 공개 배포 (HTTPS + 비밀번호)

`docker-compose.prod.yml`이 Caddy 컨테이너(`quanteo-web`)를 추가해 대시보드와 Control API를
HTTPS와 비밀번호 뒤에서 제공한다. Control API 자체에는 인증이 없으므로 공개 배포에서는
8000 포트를 호스트에 열지 않고, `quanteo-web`만 Docker 내부 네트워크로 접근한다.

## 처음 배포하기

1. Docker와 Docker Compose 2.24.4 이상을 설치한다.
2. 저장소 루트에 `.env`를 작성한다 (커밋 금지). `QUANTEO_DOMAIN`은 소문자로 쓴다.
   도메인이 없으면 공인 IP로 만든 `1-2-3-4.sslip.io` 형식의 주소를 쓸 수 있다.

   ```bash
   COMPOSE_FILE=docker-compose.yml:docker-compose.prod.yml
   QUANTEO_HOME=/home/ec2-user/quanteo-home
   QUANTEO_DOMAIN=quanteo.example.com
   ```

3. 폴더를 먼저 만든다. 없으면 Docker가 root 소유로 만들어 쓰기 권한 오류가 난다
   (소유자 UID는 1000이어야 한다).

   ```bash
   mkdir -p ~/.quanteo /home/ec2-user/quanteo-home/{config,data,caddy}
   ```

4. `quanteo.yaml.example`을 `$QUANTEO_HOME/config/quanteo.yaml`로 복사하고
   `toss.client_id`와 `toss.client_secret`을 채운다. 파일이나 `toss` 설정이 없으면
   `quanteo-core`가 시작 직후 종료되며 재시작을 반복한다.
5. `$QUANTEO_HOME/caddy/users.caddy`에 `아이디 해시`를 한 줄로 적는다. 해시는
   `docker run --rm -it caddy:2-alpine caddy hash-password`로 만든다.
   파일이 없으면 `quanteo-web`이 시작되지 않고, 비어 있으면 모든 접속이 401로 막힌다.

   ```
   quanteo $2a$14$...
   ```

6. 방화벽(AWS 보안그룹)에서 80, 443을 허용한다. 8000은 열지 않는다.
7. 저장소 루트에서 배포하고 확인한다.

   ```bash
   docker compose up -d --build
   docker compose ps -a    # core·web은 Up. screener는 비활성화 상태면 Exited (0)이 정상
   curl -s -o /dev/null -w '%{http_code}\n' https://quanteo.example.com/api/status   # 반드시 401
   ```

   마지막 결과가 `200`이면 비밀번호 없이 열린 상태이므로 즉시 `docker compose stop quanteo-web`으로
   내린다.

## Stock Miner 켜고 끄기

켜기:

1. `quanteo.yaml`의 `screener`에서 `krx.id`·`krx.pw`(KRX 회원 로그인)와 `dart.api_key`를 채우고
   `enabled: true`로 바꾼다. KRX 로그인이 없으면 종목 조회에 실패한다.
2. 서버를 재부팅해도 다시 켜지도록 `.env`에 `SCREENER_RESTART=unless-stopped`를 추가한다.
3. `docker compose up -d --force-recreate quanteo-screener`를 실행한다.

끄기: `enabled: false`로 바꾸고 `.env`에서 `SCREENER_RESTART` 줄을 지운 뒤 3번 명령을 실행한다.
이 줄을 남겨 두면 컨테이너가 종료와 재시작을 반복한다.

`screener-cache` 볼륨에는 DART 재무제표(분기별)와 KRX 시세(일별)가 쌓이며, 오래된 파일은 자동으로
지우지 않는다. `docker compose down -v`는 이 볼륨과 Caddy 인증서를 함께 지운다.

다음 실행에서는 재무제표를 다시 받느라 해외 서버에서 몇 시간 걸릴 수 있다.

- 분기가 바뀐 뒤 첫 실행: 필터를 통과한 전 종목
- 일부 연도가 없는 종목: 7일마다. 1~3월에는 전년도 사업보고서가 나오기 전이라 대부분이 해당한다.

## 운영

```bash
docker compose up -d --build            # Python·대시보드 코드 변경 반영
docker compose restart quanteo-web      # deploy/Caddyfile·비밀번호 변경 반영 (up만으로는 반영 안 됨)
docker compose restart quanteo-core     # quanteo.yaml 변경 반영
docker compose logs -f quanteo-core     # 로그
docker compose down                     # 중지
bash scripts/check_public_deploy.sh     # 인증·포트 구성 점검 (임시 컨테이너 사용)
```

공인 IP가 바뀌면 `sslip.io` 주소도 바뀐다. AWS Elastic IP로 고정하거나 `.env`의
`QUANTEO_DOMAIN`을 고친 뒤 `docker compose up -d`를 실행한다.

자동 매도는 기본으로 꺼져 있다. 켜려면 `quanteo.yaml`의 `trading.auto_sell_symbols`에 종목을 적고
실행 명령에 `--with-trading --i-understand-real-money`를 넣는다. 단, 대시보드의 주문 취소·정정은
실제 계좌에 적용된다.
