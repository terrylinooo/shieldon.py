# Executando em vários servidores

[Toda a documentação](README.md)

O Shieldon funciona da mesma forma em um único servidor e em vários
servidores de aplicação, VMs ou contêineres atrás de um balanceador de
carga, e, em cada um deles, em tantos processos worker e threads quantos o
seu servidor executar, desde que compartilhem o estado abaixo. Esta página
lista onde cada estado fica, o que precisa ser compartilhado, o que quebra
quando não é, e como executar os jobs agendados e os proxies confiáveis
entre servidores.

## Em resumo {#in-short}

Atrás de um balanceador de carga, todo servidor (e todo processo worker em
um servidor) precisa compartilhar um banco de dados para as regras, os logs
e as configurações, um armazenamento de contadores e o mesmo segredo de
CAPTCHA. Caso contrário, cada um conta por conta própria, e um cliente que
distribui suas requisições entre eles passa por baixo dos limites. Execute
os jobs agendados (a limpeza, a sincronização com a borda) em um único
servidor.

## Onde cada estado fica {#what-state-lives-where}

| Estado | Onde | Compartilhado por |
|---|---|---|
| Regras (banimentos, permissões, banimentos temporários e suas tentativas de escalonamento) | o banco de dados, `shieldon_rules` (`SqlRuleRepository`) | o banco de dados |
| Logs, se você os gravar | o banco de dados, `shieldon_logs` (`SqlLogRepository`) | o banco de dados |
| Configurações em tempo de execução, a ordem do pipeline e os interruptores | o banco de dados, `shieldon_settings` (`SqlSettingsRepository`) | o banco de dados; cada processo as lê quando constrói seus estágios |
| Estado da sincronização com a borda (última execução, entradas mantidas) | o banco de dados, `shieldon_edge_syncs`, `shieldon_edge_entries` | o banco de dados |
| Contadores dos filtros (frequência, cookie, referer, multissessão), as sondas contadas antes de um banimento, pools de limite de sessões, tokens de CAPTCHA usados, o limite de erros do slider, orçamentos de consulta e resultados memorizados dos rastreadores confiáveis, throttle de alertas | o armazenamento de contadores (`SqlCounterStore` ou `CacheCounterStore`) | o armazenamento de contadores |
| Respostas DNS para a regra de rDNS | o cache que você passa a `CachedResolver` | nada é necessário: um cache por servidor apenas consulta novamente |
| Id da sessão (os filtros de multissessão e de limite de sessões contam por ele) | o cookie de sessão do visitante, lido pela sua função `session_id` | a chave de assinatura de sessão do seu framework, a mesma em todo servidor |
| Tokens de CAPTCHA | o formulário do visitante, assinado com o `secret` do driver | o mesmo segredo em todo servidor |
| Cópias redimensionadas dos fundos do slider | `cache_directory`, no disco de cada servidor | nada é necessário: cada servidor decodifica uma imagem uma única vez |
| Arquivo de armadilha do honeypot | o arquivo que você passa a `TrapFile`, versionado com a aplicação | o deploy: todo servidor recebe o mesmo arquivo |
| Faixas da borda, se atualizadas | o diretório que você passa a `EdgeRanges.load()` | atualize-as em todo servidor ou mantenha o diretório em um armazenamento compartilhado |

Os CAPTCHAs de imagem, de prova de trabalho e de slider não guardam nada em
uma sessão: seus tokens são assinados para o IP do visitante e marcados
como usados no armazenamento de contadores, de modo que um token emitido
por um servidor só é aceito por outro quando todos os servidores têm o
mesmo `secret` e o mesmo armazenamento de contadores. reCAPTCHA e
Turnstile são verificados junto ao provedor.

Desenhar um CAPTCHA custa CPU em cada página de desafio: o CAPTCHA de
imagem e o slider desenham seus PNGs em Python puro, alguns milissegundos
cada; a prova de trabalho não custa nada no servidor, seu custo fica no
navegador.

## O que precisa ser compartilhado {#what-must-be-shared}

- **Um único banco de dados** para todos os servidores. Execute
  `SqlSchema(db).create()` uma vez por deploy.
- **Um único armazenamento de contadores**: `SqlCounterStore` no mesmo
  banco de dados (atômico), ou `CacheCounterStore` em um cache que todo
  servidor alcance, como o Redis (lê e depois grava, então requisições
  concorrentes podem perder uma contagem). Um armazenamento em processo
  (`InMemoryCounterStore`) conta apenas em um processo worker: com quatro
  workers, um cliente recebe quatro vezes os limites.
- **O mesmo segredo de CAPTCHA** em todo servidor, e a mesma chave de
  assinatura de sessão para os filtros de sessão. Os filtros de sessão
  contam pelo id da sessão no cookie do visitante, nunca pelo que a sessão
  guarda, então precisam do armazenamento de contadores compartilhado e de
  uma única chave de assinatura, não de um backend de sessão compartilhado
  nem de sticky sessions.

## O que quebra quando não é {#what-breaks-when-it-is-not}

- **Um armazenamento de contadores por processo ou por servidor.** Cada um
  conta por conta própria. Um atacante que distribui requisições entre N
  workers envia N vezes o limite antes que um filtro dispare; um token de
  CAPTCHA já usado em um é aceito novamente em outro, e cada um gasta o seu
  próprio orçamento de consultas de rastreadores confiáveis.
- **Configurações lidas uma única vez na inicialização.** Uma alteração
  armazenada com `UpdateSettings` chega imediatamente ao processo que a fez
  (por meio de `SettingsUpdated`), e aos demais quando eles construírem
  seus estágios novamente; veja
  [Aplicando alterações sem reiniciar](configuration.md#applying-changes-without-a-restart).
- **Duas sincronizações com a borda ao mesmo tempo.** A sincronização
  converge de qualquer forma, mas alguns provedores recusam alterações
  concorrentes (a Cloudflare permite uma operação em massa por vez; o AWS
  WAF e o Azure verificam um token de bloqueio). Execute-a em um único
  servidor ou mantenha um bloqueio próprio em volta dela.
- **Um segredo de CAPTCHA diferente em cada servidor.** Um token assinado
  em um servidor é recusado em outro, e o visitante vê "the check failed".

## Agendamento {#scheduling}

Execute os jobs agendados pelo cron, por um timer do systemd ou pelo
agendador da sua fila de tarefas, em um único servidor:

| Job | Frequência |
|---|---|
| `PruneExpired(...)(log_days=30)` e `counters.prune()` | Diariamente. Veja [A limpeza](actions.md#the-clean-up). |
| A sincronização com a borda (`EdgeSync.run()` ou `SyncEdge`) | A cada poucos minutos. Veja [Firewalls de borda](edge-firewalls.md#setting-it-up). |
| `alerts.flush()`, com um throttle | Pelo menos uma vez por janela de throttle. Veja [Alertas](alerts.md#how-alerts-are-sent). |
| Atualização das faixas da borda (`EdgeRanges.write()`) | Semanalmente, em todo servidor ou em um armazenamento compartilhado. |

## Proxies confiáveis atrás de um balanceador de carga e de uma borda {#trusted-proxies-behind-a-load-balancer-and-an-edge}

O endereço do cliente precisa sobreviver a cada salto:

- **Apenas um balanceador de carga.** Liste seus endereços ou sua sub-rede
  em `VisitorFactory(trusted_proxies=[...])`.
- **Uma borda (Cloudflare, CloudFront, Google, Azure Front Door) na frente
  de um balanceador de carga.** Use
  `VisitorFactory.for_edge(edge, proxies=[...])` com a sub-rede do
  balanceador de carga em `proxies`: o Shieldon então confia nas faixas da
  borda e no seu balanceador de carga, e percorre `X-Forwarded-For` da
  direita para a esquerda passando por ambos. Veja
  [Firewalls de borda](edge-firewalls.md#the-real-client-ip-behind-an-edge).
- Configure também o tratamento de proxy do seu framework para o restante
  da aplicação, e torne os servidores acessíveis apenas por meio do
  balanceador de carga; caso contrário, um cliente pode se conectar
  diretamente e informar nos cabeçalhos qualquer endereço que quiser.
- Liste os endereços dos servidores, do balanceador de carga e do gateway
  NAT na lista de permissão de IPs e no `never_block` da sincronização com
  a borda, para que nunca sejam banidos nem enviados à borda.

## Veja também {#see-also}

- [Instalação](installation.md).
- [Armazenamento](storage.md).
