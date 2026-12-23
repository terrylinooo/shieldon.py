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
  'blocklist.keepBanNote': 'never_block passa então a ser guardado no banco de dados com a lista inteira em vigor; por isso, uma alteração posterior em static_settings só vale depois de usar “Usar valor da configuração” na página Firewalls de borda.',
  'ranges.manualList': '{edge} publica a lista em um endereço novo toda semana: atualize-a com EdgeRanges.write() ou edite-a abaixo.',
  'components.how.config': 'static_settings define a ordem e quais etapas estão ativadas; o que você salva aqui tem prioridade, etapa por etapa, e “Voltar à configuração” descarta isso. As alterações valem a partir da próxima requisição; uma ordem com erro é recusada.',
  'components.fromConfig': 'A ordem é a de static_settings até você salvar uma aqui.',
  'components.resetConfirm': 'Descartar a ordem e as ativações salvas aqui? static_settings volta a defini-las a partir da próxima requisição.',
  'components.resetDone': 'O pipeline volta a seguir static_settings a partir da próxima requisição.',
  'probes.intro': 'Os grupos e os padrões deles vêm com o Shieldon; static_settings pode substituí-los (probes.catalogue) ou complementá-los (probes.extra). Desative grupos e adicione seus próprios padrões e exceções nas opções acima; um grupo adicionado por uma versão futura vem ativado. Uma rota do seu app prevalece sobre um padrão, mas um app de página única ou uma rota curinga responde a qualquer caminho: liste como exceções os caminhos que ele realmente atende.',
  'help.edge.providers.google.credentials': 'A chave JSON de uma conta de serviço apenas com networksecurity.addressGroups.get, .update e networksecurity.operations.get. Um caminho para o arquivo da chave só pode ser definido em static_settings.',
};

export default port;
