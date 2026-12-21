# Como funciona

[Toda a documentação](README.md)

Esta página explica o que o Shieldon faz com uma requisição: os termos que
utiliza, as camadas em que defende, o pipeline de inspeção pelo qual toda
requisição passa, os veredictos que pode alcançar, as regras e filtros que
chegam a eles e os banimentos que vêm em seguida. As páginas vinculadas a
partir daqui detalham cada parte por completo.

## Termos {#terms}

| Termo | Significado |
|---|---|
| Estágio | Uma etapa do pipeline de inspeção: uma regra ou um filtro. |
| Regra | Um estágio que decide com base na aparência da requisição (seu endereço, user agent, cabeçalhos, caminho). |
| Filtro | Um estágio que decide com base em como o cliente se comporta ao longo do tempo (suas contagens). |
| Componente | Um estágio criado a partir de dados em vez de código (condições e uma ação); consulte [Componentes de regras](rule-components.md). |
| Veredicto | O que um estágio decide: allow, deny, challenge ou queue. |
| Bloqueada | Uma requisição que recebeu qualquer veredicto diferente de allow. |
| Rastreador confiável | Um rastreador de mecanismo de busca (Google, Bing e outros) verificado por DNS. |
| Banimento temporário | Um banimento que começa quando um estágio (geralmente um filtro) desafia um visitante; ele termina após algum tempo ou quando o visitante resolve o CAPTCHA. |
| Banimento permanente | Um banimento que nunca termina sozinho e que um CAPTCHA não pode suspender: um banimento escalado, um banimento manual sem expiração ou um banimento solicitado por estágio sem expiração. Estes, assim como banimentos manuais com expiração, podem ser enviados aos [firewalls de borda](edge-firewalls.md). |
| Banimento manual | Um banimento que o seu código cria com `BanIp`, com ou sem expiração. Um CAPTCHA não pode suspendê-lo. |
| Banimento solicitado por estágio | Um banimento que um estágio solicita ao negar, como o do honeypot: por um dia por padrão, ou sem expiração. |

## Camadas {#layers}

![Camadas do Shieldon: as requisições passam pela lista de bloqueio de borda (Cloudflare, AWS WAF, Google Cloud Armor, Azure WAF), que descarta clientes banidos, depois por uma camada opcional de servidor executando fail2ban, e então pelo middleware ASGI ou WSGI e pipeline de inspeção da sua aplicação Python, retornando allow, deny 403, challenge CAPTCHA ou queue 503; banimentos que expiram permanecem na aplicação, enquanto banimentos permanentes (por escalada, desativada por padrão) e banimentos manuais são enviados à borda e podem ser gravados em um log para o fail2ban.](../../images/layers.svg)

O Shieldon defende em camadas. De fora para dentro, uma requisição encontra:

- **Borda.** Cloudflare, AWS WAF, Google Cloud Armor ou Azure WAF, à frente
  do servidor. Banimentos permanentes podem ser enviados para lá, de modo que
  um cliente banido é descartado antes de custar qualquer recurso ao servidor.
  Atrás de uma borda, o Shieldon lê o endereço real do cliente no cabeçalho da
  borda. Consulte [Firewalls de borda](edge-firewalls.md).
- **Servidor** (opcional). fail2ban, entre a borda e a aplicação. O Shieldon
  nunca altera o firewall do próprio servidor, mas algumas linhas suas podem
  gravar cada banimento permanente em um log lido pelo fail2ban, para que o
  firewall do servidor descarte o cliente antes que o Python seja executado.
  Isso se adequa a um único servidor que os visitantes alcançam diretamente;
  atrás de uma borda, o servidor enxerga apenas o endereço da borda. Consulte
  [fail2ban](fail2ban.md).
- **Aplicação.** O middleware é executado antes do seu código. Suas regras
  decidem com base na aparência de uma requisição, seus filtros com base no
  comportamento do cliente; um cliente suspeito recebe um CAPTCHA e um
  banimento temporário, e aquele que insiste pode ser banido em definitivo.

## O pipeline de inspeção {#the-inspection-pipeline}

![Como uma requisição percorre o pipeline de inspeção: os estágios são executados em ordem, primeiro a regra de IP e as regras armazenadas, depois os rastreadores confiáveis, o honeypot, as sondas de scanner e as demais regras, e em seguida os filtros; o primeiro estágio que retornar um veredicto decide; allow deixa a requisição passar para a aplicação, deny responde 403, challenge exibe um CAPTCHA e inicia um banimento temporário, queue responde 503; uma requisição que nenhum estágio decide é permitida.](../../images/pipeline.svg)

Cada requisição torna-se um `Visitor` (IP, user agent, cabeçalhos, sessão,
método, caminho), montado pela `VisitorFactory` a partir do environ WSGI ou do
scope ASGI. O `Firewall` a executa pelo `InspectionPipeline`: os estágios que
você listar, em ordem. O primeiro estágio que retornar um veredicto decide; um
visitante que passa por todos os estágios é permitido.

A ordem em que os estágios do próprio Shieldon fazem sentido
(`BuiltinStages.CLASSES`) e a ordem padrão do pacote PHP:

| Estágio | Ativado nos padrões do pacote PHP | A partir do que decide |
|---|---|---|
| `IpRule` | Sim | As listas de permissão e negação de IP. |
| `RuleListRule` | Sim | As permissões e banimentos armazenados no banco de dados. |
| `TrustedBotRule` | Sim | Rastreadores confiáveis: mecanismos de busca, verificados por DNS. |
| `HoneypotRule` | Sim (não faz nada até que o arquivo de armadilhas exista) | Uma requisição para uma [URL chamariz](honeypot.md). |
| `ProbeRule` | Sim | Um caminho que [scanners de vulnerabilidade](scanner-probes.md) tentam acessar. |
| `UserAgentRule` | Sim | O user agent. |
| `HeaderRule` | Sim (suas listas começam vazias) | Os cabeçalhos da requisição. |
| `RdnsRule` | Não | O nome de DNS reverso do cliente. |
| `FrequencyFilter` | Sim | Quantas requisições o cliente enviou. |
| `CookieFilter` | Não | Se o cliente executou o script do [cookie JavaScript](javascript-cookie.md). |
| `RefererFilter` | Não | Requisições sem `Referer`. |
| `MultiSessionFilter` | Não | Sessões por cliente. |
| `SessionLimitFilter` | Não | Visitantes on-line simultaneamente. |

Em Python, o pipeline contém exatamente os estágios que você listar. Mantenha
as regras antes dos filtros: um IP permitido ou um rastreador confiável pula
todos os estágios posteriores à sua regra. `OrderJudge` verifica uma ordem e
aponta os erros que encontra; consulte
[Componentes de regras](rule-components.md#the-order-check). Uma requisição que
nenhum estágio decide recebe `Verdict.undecided_allow()`, uma permissão: teste
um veredicto com `verdict.is_allowed()`, nunca comparando-o com
`Verdict.allow()`.

## Veredictos {#verdicts}

| Veredicto | O que o visitante recebe do middleware |
|---|---|
| allow | Sua aplicação. |
| deny | Uma página 403. |
| challenge | Uma página 403 com um [CAPTCHA](captcha.md). Resolvê-lo suspende o banimento temporário do visitante, reinicia suas contagens e o envia de volta à página solicitada. |
| queue | Uma página 503 informando que o site está ocupado (o limite de usuários on-line). |

`Retry-After` também é enviado com as páginas 403 quando o bloqueio termina,
propositalmente: um banimento temporário termina, e esse é o cabeçalho que os
clientes já leem para "volte mais tarde". Para um visitante que acabou de
acionar um filtro, o valor é a duração do banimento temporário, não a janela do
filtro.

Códigos internos de motivo (como `minutely_limit`) nunca são exibidos, a menos
que você passe `DefaultPages(show_reason=True)`: útil para suporte, mas informa
a um scraper qual limite ele atingiu. Consulte
[Configuração](configuration.md#the-pages-visitors-see).

## Regras {#rules}

**Regras** decidem com base na aparência da requisição:

- `IpRule`: endereços IPv4 e IPv6 e faixas CIDR. A lista de permissão vence;
  `deny_all=True` nega todos os que não estiverem permitidos.
- `RuleListRule`: as permissões e banimentos armazenados no banco de dados
  (permissões e banimentos manuais, banimentos temporários, banimentos
  solicitados pelos estágios). Passe a ele uma `Escalation` para transformar
  banimentos temporários em permanentes (veja abaixo).
- `TrustedBotRule`: Google, Bing, Yahoo, Yandex, Facebook e Twitter, além de
  qualquer rastreador que você adicionar, verificados por DNS reverso e direto.
  Um rastreador confiável é permitido; impostores que usam seu user agent são
  negados. Cada resultado é lembrado por endereço, e novos endereços são
  verificados dentro de um orçamento de consultas por cliente e no total, de
  modo que uma enxurrada de rastreadores falsos não possa prender todos os
  workers em consultas DNS.
- `HoneypotRule`: bane um cliente que requisita uma URL chamariz; consulte
  [Honeypot](honeypot.md).
- `ProbeRule`: nega os caminhos que scanners de vulnerabilidade tentam acessar,
  como `/.env` ou `/wp-login.php`, e bane um cliente que insiste; consulte
  [Sondas de scanner](scanner-probes.md).
- `UserAgentRule`: fragmentos de user agents a negar e, opcionalmente, um user
  agent vazio.
- `HeaderRule`: valores de cabeçalho a negar e cabeçalhos que todo navegador
  envia e que uma requisição deve possuir.
- `RdnsRule`: nega nomes de host sob os domínios que você listar e,
  opcionalmente, clientes sem nome de host ou cujo nome de host não resolva de
  volta. Ele consulta o DNS em toda requisição (com cache por endereço quando
  você lhe passa um `CachedResolver`) sem orçamento de consultas; portanto,
  use-o apenas atrás de algo que limite isso, como um CDN ou um limite de taxa
  no proxy.

[Configuração](configuration.md#the-stages) lista as opções de cada regra.

## Filtros {#filters}

**Filtros** contabilizam o que cada cliente faz e desafiam um cliente acima de
um limite:

- `FrequencyFilter`: requisições por segundo, minuto, hora e dia (`None`, o
  padrão, desativa um limite).
- `CookieFilter`: um cookie definido por JavaScript; consulte
  [O cookie JavaScript](javascript-cookie.md).
- `RefererFilter`: requisições sem `Referer`.
- `MultiSessionFilter`: sessões distintas por cliente. Passe ao middleware uma
  função `session_id`; consulte [Middleware e frameworks](middleware.md#sessions).
- `SessionLimitFilter`: visitantes on-line simultaneamente. Em vez de um
  desafio, um visitante acima do limite entra na fila (um 503). Visitantes são
  contados por sessão, de modo que um bot que descarta seu cookie de sessão
  ocupa um novo lugar a cada requisição: mantenha o filtro de frequência à
  frente.

Um cliente é um endereço IPv4 ou uma rede IPv6 (um `/64` por padrão,
`ipv6_prefix`). As contagens são mantidas no armazenamento de contadores, que
todos os workers devem compartilhar: `SqlCounterStore`, ou `CacheCounterStore`
sobre um cache próprio. Consulte [Armazenamento](storage.md#counter-stores).

## Banimentos {#bans}

- **Banimentos temporários.** Passe ao `Firewall` um `TemporaryBans` e um
  visitante que um estágio (geralmente um filtro) desafia é banido pelos
  `seconds` definidos (uma hora) e vê o CAPTCHA em todas as requisições até
  resolvê-lo ou até o banimento terminar. Sem ele, o desafio dura apenas
  enquanto a janela que disparou estiver ativa.
- **Escalada** (desativada, a menos que você passe uma `Escalation` ao
  `RuleListRule`). Um visitante banido que continua enviando requisições em
  rápida sucessão é banido em definitivo: `attempts` (10) requisições, cada uma
  no máximo `within` (5) segundos após a anterior; uma pausa maior que
  `reset_after` (1.800) segundos reinicia a contagem. Isso custa uma gravação
  no banco de dados por requisição de um visitante banido. Use com cautela: um
  banimento permanente nunca expira, e pessoas também acabam acionando isso
  (alguém recarregando a página de desafio, uma single-page app que dispara
  várias requisições por visualização, muitos usuários atrás de um único IP
  compartilhado, rastreadores de redes sociais que buscam um link várias
  vezes). As respostas ao CAPTCHA não contam: o middleware recebe o formulário
  do desafio sem inspecioná-lo.
- **Banimentos manuais** são criados com `BanIp` e removidos com `UnbanIp`;
  consulte [Banimentos, permissões e a limpeza](actions.md). Um CAPTCHA não
  pode suspendê-los.
- **Banimentos solicitados por estágio.** O [honeypot](honeypot.md) e as
  [sondas de scanner](scanner-probes.md) banem o próprio cliente, por um dia
  por padrão, por meio do `RequestedBans` que você passa ao `Firewall`; um
  [estágio próprio seu](extending.md#asking-for-a-ban) também pode fazê-lo.

```python
from shieldon.rules.escalation import Escalation
from shieldon.rules.requested_bans import RequestedBans

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock, Escalation(attempts=10, within=5, reset_after=1800)),
        # ...
    ]
)
firewall = Firewall(
    pipeline,
    temporary_bans=TemporaryBans(rules, clock, seconds=3600),
    requested_bans=RequestedBans(rules, clock, counters),
)
```

Os banimentos são lidos pelo `RuleListRule`. Sem ele no pipeline, banimentos
temporários ainda são armazenados, mas nada age sobre eles; portanto, deixe o
`TemporaryBans` de fora também. Banimentos permanentes podem ser enviados aos
[firewalls de borda](edge-firewalls.md) e ao [fail2ban](fail2ban.md).

## Veja também {#see-also}

- [Componentes de regras](rule-components.md): ordene os estágios, alterne-os
  e crie os seus a partir de dados.
- [Configuração](configuration.md): todas as opções das regras, filtros e
  banimentos.
- [Limitações conhecidas](known-limitations.md).
