import type { Messages } from '../en';

/**
 * shieldon.py: this port's words over the copied dictionary, on the pages
 * it serves (PANEL.md, "What differs from PHP"). The PHP package names
 * php artisan, .env, config/shieldon.php and Laravel here.
 */
const port: Partial<Messages> = {
  'edge.unreadable': 'Не удаётся прочитать состояние синхронизации. Выполните «shieldon migrate».',
  'secret.hintConfig': 'Берётся из настроек, переданных в коде (static_settings), и здесь не хранится. Значение, введённое здесь, хранится в зашифрованном виде и больше не показывается.',
  'logo.configured': 'Задан в panel.logo_url',
  'system.intro': 'Как настроена эта установка и всё ли с ней в порядке — без открытия конфигурации и запуска команд. Только чтение: ничто на этой странице не меняет настройки.',
  'system.healthIntro': 'Проверки состояния, выполняются при каждой загрузке этой страницы, без сетевых запросов.',
  'system.healthNetworkIntro': 'Проверки состояния с обращением к сети: у каждого пограничного межсетевого экрана запрошен его список.',
  'system.envVar': 'Окружение:',
  'system.storageIntro': 'Краткосрочные счётчики хранятся в хранилище счётчиков (counters.driver); правила, журнал межсетевого экрана и настройки — в базе данных (database.driver). Сброс счётчиков не снимает ни одной блокировки.',
  'system.storage.settings.what': 'Что изменено на странице «Настройки» поверх настроек, переданных в коде (static_settings).',
  'system.storage.status.per_request': 'Только этот процесс',
  'system.storage.hint.per_request': 'Хранится в памяти этого процесса ({driver}): теряется при его завершении, и у каждого рабочего процесса своя копия. Укажите в database.driver sqlite для одного сервера или mysql либо pgsql для нескольких.',
  'system.row.php': 'Python',
  'system.row.laravel': 'Серверный интерфейс',
  'system.row.app_key': 'Секретный ключ панели',
  'blocklist.keepBanNote': 'Тогда never_block будет храниться в базе данных целиком, со всем действующим списком, и последующие изменения в static_settings вступят в силу только после «Взять из конфигурации» на странице «Пограничные файрволы».',
  'ranges.manualList': '{edge} каждую неделю публикует список по новому адресу: обновите его командой EdgeRanges.write() или измените ниже.',
  'components.how.config': 'Порядок и переключатели задаёт static_settings; сохранённое здесь заменяет их поэтапно, а кнопка «Вернуть конфигурацию» это сбрасывает. Изменения действуют со следующего запроса; порядок с ошибкой не принимается.',
  'components.fromConfig': 'Порядок берётся из static_settings, пока вы не сохраните свой здесь.',
  'components.resetConfirm': 'Сбросить порядок и переключатели, сохранённые здесь? Со следующего запроса их снова будет определять static_settings.',
  'components.resetDone': 'Со следующего запроса конвейер снова следует static_settings.',
  'probes.intro': 'Группы и их шаблоны поставляются с Shieldon; в static_settings их можно заменить (probes.catalogue) или дополнить (probes.extra). Выключайте группы и добавляйте собственные шаблоны и исключения в параметрах выше; группа, добавленная в новой версии, включена. Маршрут вашего приложения важнее шаблона, но одностраничное приложение или маршрут-перехватчик (catch-all) отвечает на любой путь: перечислите пути, которые оно действительно обслуживает, как исключения.',
  'help.edge.providers.google.credentials': 'JSON-ключ сервисного аккаунта только с правами networksecurity.addressGroups.get, .update и networksecurity.operations.get. Путь к файлу ключа можно задать только в static_settings.',
};

export default port;
