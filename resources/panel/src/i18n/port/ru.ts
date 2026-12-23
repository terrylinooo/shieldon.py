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
};

export default port;
