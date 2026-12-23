import type { Messages } from '../en';

/**
 * shieldon.py: this port's words over the copied dictionary, for the keys
 * the contract README's "The frontend's own words" lists, where the PHP
 * package names its commands, its configuration and Laravel (PANEL.md,
 * "What differs from PHP").
 */
const port: Partial<Messages> = {
  'edge.unreadable': '동기화 상태를 읽을 수 없습니다. "shieldon migrate"를 실행하세요.',
  'secret.hintConfig': '여기에 저장된 값이 아니라 코드에서 전달한 설정(static_settings)에서 가져온 값입니다. 여기에서 입력한 값은 암호화되어 저장되며 다시 표시되지 않습니다.',
  'logo.configured': 'panel.logo_url에서 설정함',
  'system.intro': '설정 파일을 열거나 명령을 실행하지 않고도 이 설치가 어떻게 설정되어 있고 정상인지 확인합니다. 읽기 전용: 이 페이지에서는 어떤 설정도 바뀌지 않습니다.',
  'system.healthIntro': '상태 점검으로, 이 페이지를 열 때마다 네트워크 호출 없이 실행됩니다.',
  'system.healthNetworkIntro': '네트워크를 쓰는 상태 점검: 각 엣지 방화벽에 목록을 요청했습니다.',
  'system.envVar': '환경 변수:',
  'system.storageIntro': '수명이 짧은 카운터는 카운터 저장소(counters.driver)에, 규칙·방화벽 로그·설정은 데이터베이스(database.driver)에 보관됩니다. 카운터를 초기화해도 차단은 해제되지 않습니다.',
  'system.storage.settings.what': '설정 페이지에서 코드에서 전달한 설정(static_settings) 위에 덮어써 변경한 내용입니다.',
  'system.storage.status.per_request': '이 프로세스에만',
  'system.storage.hint.per_request': '이 프로세스의 메모리({driver})에 보관됩니다. 프로세스가 끝나면 사라지고, 워커 프로세스마다 따로 보관합니다. 서버 한 대라면 database.driver를 sqlite로, 여러 대라면 mysql이나 pgsql로 설정하세요.',
  'system.row.php': 'Python',
  'system.row.laravel': '서버 인터페이스',
  'system.row.app_key': '패널 비밀 키',
  'blocklist.keepBanNote': '이후 never_block은 현재 적용 중인 전체 목록과 함께 데이터베이스에 저장되므로, 나중에 static_settings를 변경해도 엣지 방화벽 페이지에서 “설정 파일 값 사용”을 누르기 전까지는 적용되지 않습니다.',
  'ranges.manualList': '{edge}은(는) 매주 새 주소에 목록을 게시합니다. 최신 목록을 내려받아 그 범위를 아래에 추가하세요.',
  'components.how.config': '기본 순서는 build(stages=...)에 넘긴 단계로 정해지며, 이 단계들은 켜진 상태로 실행됩니다(static_settings의 pipeline.enabled와 pipeline.disabled로 켜고 끌 수도 있습니다). 여기에서 저장한 내용은 단계별로 이를 덮어씁니다. “설정 파일로 되돌리기”를 누르면 저장한 내용을 버립니다. 변경 내용은 다음 요청부터 적용되며, 오류가 있는 순서는 저장되지 않습니다.',
  'components.fromConfig': '여기에서 순서를 저장하기 전까지는 build(stages=...)에 넘긴 순서를 따릅니다.',
  'components.resetConfirm': '여기에서 저장한 순서와 켜기/끄기를 버릴까요? 다음 요청부터 build(stages=...)에 넘긴 순서로 돌아가며, 켜기/끄기는 그 목록과 static_settings를 따릅니다.',
  'components.resetDone': '다음 요청부터 파이프라인이 다시 build(stages=...)에 넘긴 순서를 따릅니다.',
  'probes.intro': '그룹과 패턴은 Shieldon에 기본으로 포함되어 있으며, static_settings에서 교체(probes.catalogue)하거나 추가(probes.extra)할 수 있습니다. 위의 옵션에서 그룹을 끄고 직접 만든 패턴과 예외를 추가할 수 있으며, 이후 릴리스에서 추가되는 그룹은 켜진 상태로 적용됩니다. 앱의 라우트가 패턴보다 우선하지만, 싱글 페이지 앱이나 모든 경로를 받는 라우트는 어떤 경로에든 응답합니다. 실제로 제공하는 경로는 예외로 등록하세요.',
  'help.edge.providers.google.credentials': 'networksecurity.addressGroups.get, .update와 networksecurity.operations.get 권한만 있는 서비스 계정의 JSON 키입니다. 키 파일 경로는 static_settings에서만 설정할 수 있습니다.',
  // The contract's 1.3.0 list (README, "The frontend's own words").
  'edgePage.intro': '영구 차단을 Cloudflare, AWS WAF, Google Cloud Armor 또는 Azure WAF로 전송합니다. 여기에서 저장한 값은 다음 동기화부터 static_settings의 값을 대신하며, “설정 파일 값 사용”을 누르면 원래 값으로 돌아갑니다.',
  'edgePage.proxyNone': '없음: 미들웨어에 전달한 VisitorFactory가 클라이언트 IP를 결정합니다.',
  'edgePage.proxyHint': '여기가 아니라 코드(build(trusted_edge=...), 그 Setup.visitors()를 미들웨어에 전달)에서 설정합니다. 값이 잘못되면 모든 방문자의 IP가 엣지의 주소로 잡히기 때문입니다.',
  'settings.intro': '변경 내용은 다음 요청부터 적용됩니다. 여기에서 변경한 값은 static_settings의 값을 대신하며, “설정 파일 값 사용”을 누르면 원래 값으로 돌아갑니다.',
  'components.stored': '여기에서 저장해 코드의 기본값을 덮어쓴 항목: build(stages=...)의 순서에서 옮긴 경우의 순서와 “여기에서 설정함”으로 표시된 켜기/끄기. 나머지는 모두 설정 파일을 따릅니다.',
  'stage.rule_list.description': '규칙 페이지와 코드의 BanIp, AllowIp로 등록한 허용과 차단, 그리고 챌린지를 받은 방문자의 임시 차단을 적용합니다. 허용된 주소는 이후의 구성 요소를 모두 건너뛰고, 임시 차단된 주소는 차단이 끝나거나 CAPTCHA를 통과할 때까지 챌린지를 받습니다. 요청마다 데이터베이스를 한 번 조회합니다.',
  'stage.honeypot.description': '프런트엔드 빌드가 스크립트 안에 숨겨 둔 미끼 URL(TrapGenerator로 생성하고 TrapFile로 파일에 기록) 중 하나를 요청한 클라이언트를 메서드와 관계없이 차단합니다. 사람은 이 URL에 접근하지 않으며, 스크립트에서 URL을 뽑아내는 스캐너와 봇만 요청합니다. 요청은 거부되고 주소는 차단되며, 기본 차단 기간은 하루입니다. 다른 사이트를 위해 브라우저가 보낸 요청(다른 사람의 페이지에 있는 이미지 등)은 거부만 하고, 해당 옵션을 켜지 않는 한 차단하지 않습니다. 따라서 기본 설정에서는 누군가 함정을 삽입해 방문자를 차단당하게 만들 수 없습니다. IP 허용 목록, 저장된 규칙, 신뢰할 수 있는 크롤러는 자신이 통과시킨 방문자가 이 단계를 건너뛰게 하므로, 이 단계는 그보다 아래에 두세요. 크롤러라고 주장하지만 검증되지 않은 클라이언트는 최대 10분 동안만 차단됩니다. 함정 파일이 생기기 전까지는 아무것도 하지 않습니다. 메모리에서 검사합니다.',
  'stage.header.description': '다음 두 경우에 요청을 거부합니다. rules.header.deny(static_settings)에 지정한 헤더에 해당 문자열 중 하나가 포함된 경우, 그리고 필수 헤더 목록에 있는 헤더가 없거나 비어 있는 경우입니다. 헤더 이름과 문자열은 대소문자를 구분하지 않고 비교하며, 문자열은 정규 표현식이 아닌 일반 텍스트로서 값의 어느 위치에 있든 일치합니다. 두 목록 모두 기본적으로 비어 있으므로 목록을 채우기 전까지는 아무것도 거부하지 않습니다. 메모리에서 검사합니다.',
  'stage.cookie.description': '브라우저에서 스크립트가 설정하는 쿠키 없이 계속 페이지를 요청하는 클라이언트에 챌린지를 요구합니다. 레이아웃에 CookieFilter.script()의 스크립트가 있어야 하며, 없으면 모든 방문자가 몇 번의 요청 후 챌린지를 받습니다.',
  'stage.multi_session.description': '쿠키를 버리는 봇처럼 허용치보다 많은 세션을 여는 클라이언트에 챌린지를 요구합니다. Shieldon 미들웨어에 세션 ID를 읽는 함수(session_id)를 전달해야 하며, 하나의 공유 주소를 쓰는 사람들은 한도를 함께 씁니다.',
  'help.edge.sync_on_change': '끄면 예약된 shieldon edge-sync만 변경 내용을 전송합니다.',
  'system.storage.custom': 'Shieldon의 저장소 대신 전달된 앱 자체 저장소:',
  'system.storage.hint.undefined': '저장소나 연결이 설정(database.driver, counters.driver)에 지정되어 있지 않습니다. 자세한 내용은 아래 상태 점검을 확인하세요.',
  'apiDocs.mcp.limit.never_block': '서버 자체의 주소(edge.never_block)',
  'system.configCached': '구성(ShieldonConfig와 SHIELDON_ 환경 변수)은 프로세스가 시작될 때 읽으므로, 변경은 다시 시작한 뒤에야 적용됩니다.',
  'system.routesCached': '패널의 라우트는 프로세스가 시작될 때 정해지므로, 패널을 켜거나 끈 변경은 다시 시작한 뒤에야 적용됩니다.',
  'mcp.status.not_routed': 'Python 버전에서는 아직 지원하지 않음',
  'mcp.disabledHint': 'Python 버전에는 아직 MCP 서버가 없습니다. 이후 릴리스에서 추가됩니다.',
  'mcp.notInstalledHint': 'Python 버전에는 아직 MCP 서버가 없습니다. 이후 릴리스에서 추가됩니다.',
  'mcp.notRoutedHint': 'Python 버전에는 아직 MCP 서버가 없습니다. 이후 릴리스에서 추가됩니다.',
  'mcp.install': 'MCP 서버: Python 버전에서는 아직 지원하지 않음',
  'system.hint.restNotRouted': 'Python 버전은 아직 REST API를 제공하지 않습니다. 이후 릴리스에서 추가됩니다.',
  'system.state.not_routed': 'Python 버전에서는 아직 지원하지 않음',
  'system.state.auth_mode.gate': '앱 사용자(Python 버전에서는 아직 지원하지 않음)',
  'system.row.mcp_package': 'MCP 지원 설치됨',
  'apiDocs.status.not_routed': 'Python 버전에서는 아직 지원하지 않음',
  'apiDocs.disabledHint': 'Python 버전은 아직 REST API를 제공하지 않습니다. 아래는 제공을 시작하면 제공될 내용입니다.',
  'apiDocs.notRoutedHint': 'Python 버전은 아직 REST API를 제공하지 않습니다. 이후 릴리스에서 추가됩니다.',
  'apiDocs.mcp.noSchemas': 'Python 버전에는 아직 MCP 서버가 없어 도구 목록이 매개변수 없이 표시됩니다.',
};

export default port;
