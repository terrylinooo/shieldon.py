import type { Messages } from '../en';

/**
 * shieldon.py: this port's words over the copied dictionary, for the keys
 * the contract README's "The frontend's own words" lists, where the PHP
 * package names its commands, its configuration and Laravel (PANEL.md,
 * "What differs from PHP").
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
  'ranges.manualList': '{edge} publica a lista em um endereço novo toda semana: baixe a mais recente e adicione as faixas dela abaixo.',
  'components.how.config': 'As etapas passadas a build(stages=...) definem a ordem padrão e rodam ativadas (pipeline.enabled e pipeline.disabled em static_settings podem ativar ou desativar etapas); o que você salva aqui tem prioridade, etapa por etapa, e “Voltar à configuração” descarta isso. As alterações valem a partir da próxima requisição; uma ordem com erro é recusada.',
  'components.fromConfig': 'A ordem é a passada a build(stages=...) até você salvar uma aqui.',
  'components.resetConfirm': 'Descartar a ordem e as ativações salvas aqui? A partir da próxima requisição, volta a valer a ordem passada a build(stages=...), e as ativações vêm dessa lista e de static_settings.',
  'components.resetDone': 'O pipeline volta a seguir a ordem passada a build(stages=...) a partir da próxima requisição.',
  'probes.intro': 'Os grupos e os padrões deles vêm com o Shieldon; static_settings pode substituí-los (probes.catalogue) ou complementá-los (probes.extra). Desative grupos e adicione seus próprios padrões e exceções nas opções acima; um grupo adicionado por uma versão futura vem ativado. Uma rota do seu app prevalece sobre um padrão, mas um app de página única ou uma rota curinga responde a qualquer caminho: liste como exceções os caminhos que ele realmente atende.',
  'help.edge.providers.google.credentials': 'A chave JSON de uma conta de serviço apenas com networksecurity.addressGroups.get, .update e networksecurity.operations.get. Um caminho para o arquivo da chave só pode ser definido em static_settings.',
  // The contract's 1.3.0 list (README, "The frontend's own words").
  'edgePage.intro': 'Envie os bloqueios permanentes para Cloudflare, AWS WAF, Google Cloud Armor ou Azure WAF. Um valor salvo aqui substitui o de static_settings a partir da próxima sincronização; “Usar valor da configuração” restaura o original.',
  'edgePage.proxyNone': 'Nenhuma: a VisitorFactory passada ao middleware define o IP do cliente.',
  'edgePage.proxyHint': 'Definido no código (build(trusted_edge=...), cujo Setup.visitors() é passado ao middleware), não aqui: um valor errado faria todos os visitantes aparecerem com o endereço da borda.',
  'settings.intro': 'As alterações valem a partir da próxima requisição. Um valor alterado aqui substitui o de static_settings; “Usar valor da configuração” restaura o original.',
  'components.stored': 'Salvo aqui por cima dos valores do código: a ordem, se mudou em relação à passada a build(stages=...), e as etapas marcadas como “Definido aqui”. O resto segue a configuração.',
  'stage.rule_list.description': 'Aplica as permissões e os bloqueios da página Regras e de BanIp e AllowIp no código, além dos bloqueios temporários de visitantes desafiados. Um endereço permitido pula todos os componentes seguintes; um bloqueado temporariamente é desafiado até o bloqueio acabar ou ele passar no CAPTCHA. Uma consulta ao banco de dados por requisição.',
  'stage.honeypot.description': 'Bloqueia o cliente que acessa uma das URLs isca que o build do seu front-end esconde nos scripts (geradas por TrapGenerator e gravadas por TrapFile), seja qual for o método. Nenhuma pessoa as segue: só scanners e bots que extraem URLs de scripts as acessam. A requisição é negada e o endereço é bloqueado, por padrão por um dia. Uma requisição do navegador feita para outro site, como uma imagem na página de outra pessoa, é negada mas não bloqueia, a menos que você ative essa opção; assim, por padrão, ninguém consegue fazer seus visitantes serem bloqueados incorporando uma armadilha. Mantenha-o abaixo da lista de permissões de IP, das regras guardadas e dos rastreadores confiáveis, que deixam os visitantes deles pularem esta etapa; um cliente que diz ser rastreador mas não pôde ser verificado fica bloqueado por no máximo 10 minutos. Não faz nada até o arquivo de armadilhas existir. Verificado em memória.',
  'stage.header.description': 'Nega uma requisição em dois casos: um cabeçalho citado em rules.header.deny (static_settings) contém um dos textos dele, ou um cabeçalho da lista Cabeçalhos obrigatórios está ausente ou vazio. Nomes de cabeçalhos e textos são comparados sem diferenciar maiúsculas de minúsculas, e um texto corresponde em qualquer parte do valor, como texto simples, não como expressão regular. As duas listas vêm vazias por padrão, então nada é negado até você preencher uma delas. Verificado em memória.',
  'stage.cookie.description': 'Desafia clientes que continuam pedindo páginas sem o cookie que um script define no navegador. Exige CookieFilter.script() no seu layout; sem isso, todo visitante é desafiado depois de algumas requisições.',
  'stage.multi_session.description': 'Desafia o cliente que abre mais sessões do que o permitido, como fazem os bots que descartam cookies. Exige passar ao middleware do Shieldon uma função session_id que leia o ID da sessão; pessoas atrás de um mesmo endereço compartilhado dividem o limite.',
  'help.edge.sync_on_change': 'Caso contrário, só o shieldon edge-sync agendado envia as alterações.',
  'system.storage.custom': 'Armazenamento do próprio app, passado no lugar do Shieldon:',
  'system.storage.hint.undefined': 'O store ou a conexão não está definido na configuração (database.driver, counters.driver); as verificações de saúde abaixo dão mais detalhes.',
  'apiDocs.mcp.limit.never_block': 'os endereços do próprio servidor (edge.never_block);',
  'system.configCached': 'A configuração (ShieldonConfig e as variáveis SHIELDON_) é lida quando o processo inicia, então uma alteração só vale depois de reiniciá-lo.',
  'system.routesCached': 'As rotas do painel são definidas quando o processo inicia, então ativar ou desativar o painel só vale depois de reiniciá-lo.',
  'mcp.status.not_routed': 'Ainda não disponível na versão para Python',
  'mcp.disabledHint': 'A versão para Python ainda não tem servidor MCP: ele chega em uma versão futura.',
  'mcp.notInstalledHint': 'A versão para Python ainda não tem servidor MCP: ele chega em uma versão futura.',
  'mcp.notRoutedHint': 'A versão para Python ainda não tem servidor MCP: ele chega em uma versão futura.',
  'mcp.install': 'Servidor MCP: ainda não disponível na versão para Python',
  'system.hint.restNotRouted': 'A versão para Python ainda não oferece a API REST: ela chega em uma versão futura.',
  'system.state.not_routed': 'Ainda não disponível na versão para Python',
  'system.state.auth_mode.gate': 'Os usuários do app (ainda não disponível na versão para Python)',
  'system.row.mcp_package': 'Suporte a MCP instalado',
  'apiDocs.status.not_routed': 'Ainda não disponível na versão para Python',
  'apiDocs.disabledHint': 'A versão para Python ainda não oferece a API REST. Isto é o que ela vai oferecer quando chegar.',
  'apiDocs.notRoutedHint': 'A versão para Python ainda não oferece a API REST: ela chega em uma versão futura.',
  'apiDocs.mcp.noSchemas': 'A versão para Python ainda não tem servidor MCP, então as ferramentas aparecem sem os parâmetros.',
};

export default port;
