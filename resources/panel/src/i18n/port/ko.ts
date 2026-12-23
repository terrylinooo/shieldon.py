import type { Messages } from '../en';

/**
 * shieldon.py: this port's words over the copied dictionary, on the pages
 * it serves (PANEL.md, "What differs from PHP"). The PHP package names
 * php artisan, .env, config/shieldon.php and Laravel here.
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
  'ranges.manualList': '{edge}은(는) 매주 새 주소에 목록을 게시합니다. EdgeRanges.write() 명령으로 갱신하거나 아래에서 편집하세요.',
  'components.how.config': '순서와 켜기/끄기는 static_settings에서 정하며, 여기에서 저장한 내용은 단계별로 이를 덮어씁니다. “설정 파일로 되돌리기”를 누르면 저장한 내용을 버립니다. 변경 내용은 다음 요청부터 적용되며, 오류가 있는 순서는 저장되지 않습니다.',
  'components.fromConfig': '여기에서 순서를 저장하기 전까지는 static_settings의 순서를 따릅니다.',
  'components.resetConfirm': '여기에서 저장한 순서와 켜기/끄기를 버릴까요? 다음 요청부터 다시 static_settings가 이를 결정합니다.',
  'components.resetDone': '다음 요청부터 파이프라인이 다시 static_settings를 따릅니다.',
  'probes.intro': '그룹과 패턴은 Shieldon에 기본으로 포함되어 있으며, static_settings에서 교체(probes.catalogue)하거나 추가(probes.extra)할 수 있습니다. 위의 옵션에서 그룹을 끄고 직접 만든 패턴과 예외를 추가할 수 있으며, 이후 릴리스에서 추가되는 그룹은 켜진 상태로 적용됩니다. 앱의 라우트가 패턴보다 우선하지만, 싱글 페이지 앱이나 모든 경로를 받는 라우트는 어떤 경로에든 응답합니다. 실제로 제공하는 경로는 예외로 등록하세요.',
  'help.edge.providers.google.credentials': 'networksecurity.addressGroups.get, .update와 networksecurity.operations.get 권한만 있는 서비스 계정의 JSON 키입니다. 키 파일 경로는 static_settings에서만 설정할 수 있습니다.',
};

export default port;
