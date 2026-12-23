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
};

export default port;
