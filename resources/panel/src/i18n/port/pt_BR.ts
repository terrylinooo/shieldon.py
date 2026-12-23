import type { Messages } from '../en';

/**
 * shieldon.py: this port's words over the copied dictionary, on the pages
 * it serves (PANEL.md, "What differs from PHP"). The PHP package names
 * php artisan, .env, config/shieldon.php and Laravel here.
 */
const port: Partial<Messages> = {
  'edge.unreadable': 'Não foi possível ler o estado da sincronização. Execute "shieldon migrate".',
  'secret.hintConfig': 'Vem das configurações passadas no código (static_settings) e não fica guardado aqui. Um valor informado aqui é guardado criptografado e nunca mais exibido.',
  'logo.configured': 'Definido em panel.logo_url',
  'system.intro': 'Como esta instalação está configurada e se está saudável, sem abrir a configuração nem executar comandos. Somente leitura: nada nesta página altera uma configuração.',
  'system.healthIntro': 'As verificações de saúde, executadas sempre que esta página é carregada, sem chamadas de rede.',
  'system.healthNetworkIntro': 'As verificações de saúde com rede: cada firewall de borda foi consultado sobre sua lista.',
  'system.envVar': 'Ambiente:',
  'system.storageIntro': 'Os contadores de curta duração ficam no armazenamento de contadores (counters.driver); as regras, o log do firewall e as configurações, no banco de dados (database.driver). Zerar os contadores não remove nenhum bloqueio.',
  'system.storage.settings.what': 'O que foi alterado na página Configurações, por cima das configurações passadas no código (static_settings).',
  'system.storage.status.per_request': 'Só este processo',
  'system.storage.hint.per_request': 'Mantido na memória deste processo ({driver}): perdido quando ele termina, e cada processo worker mantém o seu. Defina database.driver como sqlite em um único servidor, ou como mysql ou pgsql em vários.',
  'system.row.php': 'Python',
  'system.row.laravel': 'Interface do servidor',
  'system.row.app_key': 'Chave secreta do painel',
};

export default port;
