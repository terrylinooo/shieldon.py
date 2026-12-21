# 알려진 제한 사항

[전체 문서](README.md)

Shieldon for Python이 하지 않는 일, 또는 하더라도 트레이드오프가 있어
의존하기 전에 알아 두어야 할 사항입니다.

- **차단은 주소 단위, 집계는 네트워크 단위입니다.** 임시 차단과 단계적 차단은 IP
  주소 단위로 이루어지지만, 필터는 IPv6 클라이언트를 `/64`
  (`ipv6_prefix`) 단위로 집계합니다. `/64` 안에서 주소를 바꿔 가며 쓰는
  클라이언트는 집계가 공유되므로 곧바로 다시 필터에 걸리지만, 새 주소마다
  차단은 따로 받습니다. 차단을 네트워크 단위로 걸면 그 네트워크를 공유하는
  모든 사용자가 함께 차단되며, `/64`에 대한 영구 차단은 기본값으로 삼기에는
  너무 무딘 수단입니다.
- **방화벽은 실패 시 닫힘(fail closed)으로 동작합니다.** 데이터베이스가
  다운되면 미들웨어를 거치는 요청은 검사 없이 통과하는 대신 실패합니다
  ([설치](installation.md#create-the-tables) 참고).
- **코어는 동기 방식입니다.** 저장소와 DNS 조회는 블로킹됩니다. ASGI
  미들웨어는 방화벽을 워커 스레드(`asyncio.to_thread`)에서 실행하므로
  이벤트 루프는 기다리지 않지만, 각 요청은 검사받는 동안 기본 executor의
  스레드 하나를 점유합니다.
- **DNS 조회는 워커를 블로킹합니다.** 신뢰할 수 있는 크롤러 규칙과 rDNS
  규칙은 리졸버가 응답할 때까지 스레드를 블로킹합니다. 신뢰할 수 있는
  크롤러는 조회 횟수를 제한합니다. 리졸버의 타임아웃은 짧게 유지하고(예:
  `/etc/resolv.conf`의 `options timeout:1 attempts:1` 또는 로컬 캐싱
  리졸버), `RdnsRule`에는 `CachedResolver`를 전달하세요.
- **MySQL upsert는 `VALUES(column)`을 사용합니다.** MySQL 8.0.20부터
  사용 중단(deprecated)되었지만 여전히 지원되므로, MariaDB와 MySQL 5.7에서도
  계속 동작합니다.
- **관리자 패널, REST API, MCP 서버가 없습니다.** 이들은 PHP 패키지의
  Laravel 통합 기능입니다. Python 포팅판은 직접 관리 페이지를 만들 수 있도록
  그 기반이 되는 액션, 쿼리, 검사(`BanIp`, `UpdateSettings`,
  `ArrangePipeline`, `OrderJudge`, `PipelineTrial`, `Dashboard`)를
  제공합니다.
- **챌린지 폼에 속도 제한이 없습니다.** 미들웨어는 PHP 패키지의 라우트처럼
  `/shieldon/challenge` 앞에 스로틀을 추가할 수 없습니다. 프록시에
  설정하세요([CAPTCHA 드라이버](captcha.md#the-challenge-form) 참고).
- **구성 요소**는 쿼리 문자열이나 본문을 읽을 수 없습니다(`Visitor`는 둘 다
  가지고 있지 않음).
- **Shieldon은 서버 자체의 방화벽을 절대 변경하지 않습니다.** 웹
  애플리케이션은 root로 실행되어서는 안 되므로, nftables와 iptables는
  설계상 건드리지 않습니다. Python이 실행되기 전에 차단된 클라이언트를
  끊으려면 [엣지 방화벽](edge-firewalls.md)을 사용하거나, 직접 접근하는
  단일 서버라면 [fail2ban](fail2ban.md)을 사용하세요.

## 함께 보기 {#see-also}

- [PORTING.md](../../../PORTING.md): PHP 패키지와 의도적으로 다른 모든 부분.
- [CHANGELOG.md](../../../CHANGELOG.md).
