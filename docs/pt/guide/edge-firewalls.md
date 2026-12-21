# Firewalls de borda

[Toda a documentação](README.md)

O Shieldon decide quem é banido; um firewall de borda (Cloudflare, AWS WAF,
Google Cloud Armor, Azure WAF) pode descartar esses clientes antes que
cheguem ao servidor. Esta página aborda o que é enviado e o que nunca é,
como configurar a sincronização, a configuração e os limites de cada
provedor, e a leitura do endereço real do cliente atrás de uma borda.

- [O que é enviado](#what-is-pushed)
- [O que nunca é enviado](#what-is-never-pushed)
- [Como funciona a sincronização](#how-the-sync-works)
- [Configuração](#setting-it-up)
- [Provedores](#providers)
- [O IP real do cliente atrás de uma borda](#the-real-client-ip-behind-an-edge)

## O que é enviado {#what-is-pushed}

- **Banimentos permanentes e banimentos manuais**: todo banimento manual
  (com ou sem expiração), banimentos temporários escalonados para
  permanentes e banimentos definitivos solicitados por um estágio (do
  [honeypot](honeypot.md), das [sondas de scanner](scanner-probes.md), com
  `ban_seconds=None`). Um banimento com expiração solicitado por um estágio
  não é enviado: ele causaria rotatividade constante na lista da borda e
  poderia empurrar os banimentos manuais para além do limite.
- **Banimentos temporários permanecem na aplicação.** O firewall desafia
  esses visitantes, e resolver o CAPTCHA remove o banimento, o que um
  cliente descartado na borda nunca conseguiria fazer.
- **Banimentos manuais primeiro, depois os mais recentes, até um limite**
  (`max_entries`, 1.000 por padrão), para que banimentos automáticos nunca
  ocupem o lugar de um banimento manual. Banimentos mais antigos além do
  limite permanecem no firewall, que continua recusando-os. Mantenha o
  limite dentro da cota do provedor (veja cada [provedor](#providers)).

`DesiredBlocklist.pushes(rule)` é o teste: ele informa se uma regra
armazenada é uma das que a sincronização envia.

## O que nunca é enviado {#what-is-never-pushed}

Uma entrada nunca é enviada quando compartilha qualquer endereço com:

- uma faixa de uso especial: espaço privado, loopback, link-local, CGNAT,
  documentação, benchmarking, multicast e reservado;
- `never_block`: endereços e faixas listados por você, como os endereços
  do próprio servidor, seus balanceadores de carga e o escritório;
- `allowed`: a lista de permissão de IPs que o seu `IpRule` usa;
- um rastreador verificado por `TrustedBotRule`, quando você passa o seu
  `is_verified` como `is_trusted_bot`.

## Como funciona a sincronização {#how-the-sync-works}

Cada execução lê a lista do provedor, compara com os banimentos que devem
estar lá e aplica a diferença, primeiro as remoções, de modo que banimentos
removidos e expirados saem da lista, e uma execução com falha, uma
indisponibilidade no provedor ou uma edição manual são corrigidas na
execução seguinte. O Shieldon remove tudo o que ele próprio não colocou lá,
portanto **dê ao Shieldon uma lista exclusiva para ele**, bloqueada por uma
regra de WAF. Nenhum SDK de nuvem é necessário: a comunicação com cada
provedor passa pelo cliente HTTP da biblioteca padrão, com as requisições
da AWS assinadas com Signature Version 4 e a chave da conta de serviço do
Google com um assinador RSA embutido. Nada aqui roda no caminho da
requisição, então uma indisponibilidade na borda nunca deixa o seu site
mais lento.

## Configuração {#setting-it-up}

Execute a sincronização pelo cron, por exemplo a cada cinco minutos, em um
único servidor, com o mesmo armazenamento de regras da sua aplicação:

```python
import os
import sys

from shieldon.edge.desired_blocklist import DesiredBlocklist
from shieldon.edge.edge_providers import EdgeProviders
from shieldon.edge.edge_safety import EdgeSafety
from shieldon.edge.edge_sync import EdgeSync
from shieldon.edge.urllib_edge_http import UrllibEdgeHttp
from shieldon.http_client.urllib_client import UrllibClient

http = UrllibEdgeHttp(UrllibClient(timeout=10))

sync = EdgeSync(
    DesiredBlocklist(
        rules,
        # Never pushed: your own servers and load balancers, and the list IpRule allows.
        EdgeSafety(never_block=["198.51.100.10", "2001:db8::10"], allowed=config.IP_ALLOW),
        max_entries=5000,  # the most recent bans first; keep it within your plan's list limit
    ),
    EdgeProviders.from_settings(
        http,
        {
            "cloudflare_api_token": os.environ.get("SHIELDON_CLOUDFLARE_API_TOKEN"),
            "cloudflare_account_id": os.environ.get("SHIELDON_CLOUDFLARE_ACCOUNT_ID"),
            "cloudflare_list_id": os.environ.get("SHIELDON_CLOUDFLARE_LIST_ID"),
        },
    ),
)

# python shieldon_edge.py --dry-run shows the difference and changes nothing.
for result in sync.run(dry_run="--dry-run" in sys.argv).values():
    print(result.summary())
```

- `EdgeProviders.from_settings()` constrói um provedor para cada conjunto
  de configurações que esteja completo e deixa de fora aqueles cujas
  configurações estejam vazias ou ausentes. Um que esteja definido, mas
  malformado, fica de fora e é reportado (um `InvalidEdgeSetting` que
  identifica a chave com problema, ao seu callable `report` ou ao logger
  `shieldon.edge`), e os demais continuam sincronizando. As chaves de cada
  provedor estão listadas em [Provedores](#providers).
- `run()` nunca lança exceção por causa de um provedor: cada resultado
  informa o que mudou (`added`, `removed`, `held`, `excluded`, `over_cap`)
  e, em caso de falha, o motivo (`error`), com as credenciais ocultadas;
  `summary()` é uma única linha.
- Execute uma sincronização por vez para cada lista: mantenha um bloqueio
  próprio se dois servidores puderem executá-la ao mesmo tempo.
- Para que um banimento chegue à borda antes da próxima execução, execute a
  sincronização também após um banimento, a partir de uma thread ou da sua
  fila de tarefas, nunca dentro da requisição.

### Registrando cada execução {#keeping-each-run}

`SyncEdge` executa o mesmo `EdgeSync` e registra cada execução em um
`EdgeStateRepository` (`SqlEdgeStateRepository`), para um health check ou
uma página de administração própria; ele dispara `EdgeSynced`:

```python
from shieldon.actions.sync_edge import SyncEdge
from shieldon.storage.sql.sql_edge_state_repository import SqlEdgeStateRepository

state = SqlEdgeStateRepository(db)
results = SyncEdge(sync, state, clock)(dry_run=False)

for record in state.syncs():
    print(record.name, record.synced_at, record.held)
```

Um dry run não altera nada e não registra nada. As configurações em tempo
de execução `edge.drivers`, `edge.max_entries`, `edge.never_block`,
`edge.dry_run`, `edge.skip_trusted_bots` e
`edge.providers.<provider>.<field>` (os campos abaixo, com as credenciais
seladas; veja [Configuração](configuration.md#credentials)) guardam as
mesmas escolhas, caso você permita que um administrador as altere.

## Provedores {#providers}

Os nomes dos provedores são `cloudflare`, `aws`, `google` e `azure`. Cada
seção traz a configuração com o menor conjunto de permissões, as
configurações que `EdgeProviders.from_settings()` lê e os limites dentro
dos quais manter `max_entries`.

### Cloudflare {#cloudflare}

Uma **IP list** em nível de conta, usada por uma **WAF custom rule** em
cada zona que deva descartar os clientes.

1. Crie uma lista personalizada do tipo IP na conta (Manage Account >
   Configurations > Lists), por exemplo `shieldon_bans`. Não a use para
   mais nada: a sincronização remove tudo o que ela mesma não colocou lá.
2. Adicione uma regra personalizada de WAF à zona, expressão
   `ip.src in $shieldon_bans`, ação Block
   ([usando listas em expressões](https://developers.cloudflare.com/waf/tools/lists/use-in-expressions/)).
3. Crie um token de API com a única permissão **Account Filter Lists Edit**
   para aquela conta.
4. Configure `cloudflare_api_token`, `cloudflare_account_id` e
   `cloudflare_list_id` (32 caracteres hexadecimais cada para os ids; o id
   da lista fica na URL da lista no painel).

Limites ([listas personalizadas](https://developers.cloudflare.com/waf/tools/lists/custom-lists/)):

- Uma lista de IPs aceita endereços e faixas IPv4 de /8 a /32 e endereços
  e faixas IPv6 de /12 a /128; faixas mais amplas são recusadas.
- Itens de lista somando todas as listas personalizadas: 10.000 nos planos
  Free, Pro e Business, 500.000 no Enterprise; uma lista personalizada no
  Free. Defina `max_entries` abaixo do limite do seu plano menos o que
  outras listas contêm.
- No máximo 1.000.000 de alterações de itens e no máximo 30.000 requisições
  de API que alteram itens em 12 horas. Cada lote é uma requisição; com o
  lote padrão de 1.000 e uma execução a cada cinco minutos, nenhum dos
  limites chega perto.

### AWS WAF {#aws-waf}

Dois **IP sets**, um `IPV4` e um `IPV6` (um IP set armazena uma versão de
endereço), cada um referenciado por uma instrução de referência a IP set em
uma regra Block da web ACL. Um único provedor mantém ambos; forneça apenas
um conjunto e os banimentos da outra versão ficam de fora como não
suportados.

1. Crie os IP sets na Região da web ACL (para CloudFront, escopo
   `CLOUDFRONT` em `us-east-1`), por exemplo `shieldon-v4` (IPv4) e
   `shieldon-v6` (IPv6), vazios. Não os use para mais nada.
2. Adicione uma regra à web ACL: correspondência "IP set" em cada conjunto,
   ação Block (ou uma regra com uma instrução OR sobre ambos).
3. Crie uma identidade IAM para a sincronização com apenas esta política
   (os dois ARNs ficam na página de cada IP set):

   ```json
   {
     "Version": "2012-10-17",
     "Statement": [{
       "Effect": "Allow",
       "Action": ["wafv2:GetIPSet", "wafv2:UpdateIPSet"],
       "Resource": [
         "arn:aws:wafv2:us-east-1:123456789012:regional/ipset/shieldon-v4/a1b2c3d4-...",
         "arn:aws:wafv2:us-east-1:123456789012:regional/ipset/shieldon-v6/a1b2c3d4-..."
       ]
     }]
   }
   ```

   Com `aws_scope` `CLOUDFRONT`, os conjuntos são globais, então seus ARNs
   têm o formato
   `arn:aws:wafv2:us-east-1:123456789012:global/ipset/shieldon-v4/...`.
4. Configure `aws_access_key_id`, `aws_secret_access_key`, `aws_region`,
   `aws_ipv4_set_name` com `aws_ipv4_set_id`, `aws_ipv6_set_name` com
   `aws_ipv6_set_id`, e `aws_scope` (`REGIONAL`, padrão, ou `CLOUDFRONT`).
   Com credenciais temporárias, também `aws_session_token`; elas expiram,
   portanto o que quer que execute a sincronização precisa renová-las.

As Regiões comerciais e GovCloud (`us-gov-*`) são suportadas; as Regiões
da China (`cn-*`) e isoladas (`*-iso*-*`) são recusadas como erro de
configuração em `aws_region`. Os endereços saem em notação CIDR
(`192.0.2.44/32`).

Limites ([cotas do AWS WAF](https://docs.aws.amazon.com/waf/latest/developerguide/limits.html)):
10.000 endereços em notação CIDR por IP set (fixo; o provedor se recusa a
gravar mais, então mantenha `max_entries` dentro de 10.000 por versão); 100
IP sets por conta e Região por padrão; uma chamada por segundo para uma
ação Update e cinco por segundo para uma ação Get, por conta e Região,
dentro das quais o lote de 10.000 mantém a execução com folga.

### Google Cloud Armor {#google-cloud-armor}

Uma regra de política de segurança do Cloud Armor comporta apenas dez
faixas, portanto os banimentos vão para **address groups** do Network
Security referenciados por uma regra deny. Um grupo é IPv4 ou IPv6, fixo
na criação, assim como sua capacidade, então o provedor mantém dois, um
por versão (qualquer um pode ser omitido). Grupos de endereços exigem o
**Cloud Armor Enterprise** e funcionam apenas com políticas de segurança
globais de backend.

1. Ative a Network Security API (`networksecurity.googleapis.com`).
2. Crie os grupos, por exemplo:

   ```sh
   gcloud network-security address-groups create shieldon-v4 \
       --location global --type IPv4 --capacity 10000 --purpose CLOUD_ARMOR
   gcloud network-security address-groups create shieldon-v6 \
       --location global --type IPv6 --capacity 10000 --purpose CLOUD_ARMOR
   ```

3. Adicione uma regra deny à política de segurança de backend, expressão
   `evaluateAddressGroup('shieldon-v4', origin.ip) || evaluateAddressGroup('shieldon-v6', origin.ip)`.
4. Crie uma conta de serviço e uma chave JSON para ela, e conceda-lhe, no
   projeto, um papel personalizado apenas com
   `networksecurity.addressGroups.get`,
   `networksecurity.addressGroups.update` e
   `networksecurity.operations.get`. O papel predefinido Compute Network
   Admin também funciona, mas concede muito mais.
5. Configure `google_credentials` (o próprio JSON da chave ou o caminho do
   arquivo que o contém, legível apenas pela sincronização),
   `google_ipv4_group` e/ou `google_ipv6_group`, e opcionalmente
   `google_project_id` (o `project_id` da chave por padrão) e
   `google_location` (`global`).

Limites ([cotas](https://docs.cloud.google.com/armor/quotas)): um grupo
comporta até a capacidade definida na sua criação, no máximo 150.000 faixas
IPv4 ou 50.000 faixas IPv6; uma chamada altera no máximo 50.000 faixas IPv4
ou 20.000 faixas IPv6. Mantenha `max_entries` dentro da capacidade dos
grupos; além dela o Google recusa a alteração e o resultado informa isso.

### Azure WAF {#azure-waf}

Regras personalizadas com uma condição `IPMatch` em uma política de WAF de
**Front Door** ou **Application Gateway**. O provedor gerencia as regras
chamadas `{prefix}1`, `{prefix}2`, ... (`ShieldonBans1`, ... por padrão)
com prioridades de `azure_first_priority` em diante (90 a 99 por padrão), e
deixa todas as outras regras e configurações da política como as leu. Uma
regra comporta no máximo 600 faixas, então os banimentos são divididos em
quantas regras forem necessárias, até `azure_max_rules` (10 por padrão).

1. Crie (ou escolha) a política de WAF associada ao endpoint do Front Door
   ou ao Application Gateway. Mantenha livres as prioridades de
   `azure_first_priority` a `azure_first_priority + azure_max_rules - 1`: a
   sincronização se recusa a rodar enquanto outra regra ocupar uma delas.
2. Registre um aplicativo no Entra ID, crie um segredo de cliente para ele
   e conceda à sua entidade de serviço, apenas na política, um papel
   personalizado com:
   - Front Door: `Microsoft.Network/frontDoorWebApplicationFirewallPolicies/read`
     e `/write`;
   - Application Gateway: `Microsoft.Network/ApplicationGatewayWebApplicationFirewallPolicies/read`
     e `/write`.
3. Configure `azure_tenant_id`, `azure_client_id`, `azure_client_secret`,
   `azure_subscription_id`, `azure_resource_group`, `azure_policy_name`,
   `azure_policy_type` (`front_door`, padrão, ou `application_gateway`), e
   opcionalmente `azure_rule_prefix`, `azure_first_priority`,
   `azure_max_rules`, `azure_values_per_rule`, `azure_match_variable` e
   `azure_ipv6` (abaixo).

O endereço que uma regra compara:

- O Front Door tem `SocketAddr`, o endereço que se conectou ao Front Door,
  e `RemoteAddr`, o endereço original do cliente, geralmente de
  `X-Forwarded-For`, que o cliente pode escrever. O provedor usa
  `SocketAddr` por padrão, um endereço que um cliente banido não consegue
  alterar. `azure_match_variable` precisa concordar com o cabeçalho de onde
  o Shieldon lê o IP do cliente: com `SocketAddr`, leia `X-Azure-SocketIP`
  (o que `VisitorFactory.for_edge(TrustedEdge.AZURE)` lê), nunca
  `X-Azure-ClientIP`, ou o Shieldon bane um endereço que o cliente escreveu
  e a regra de borda compara outro. Defina `RemoteAddr` apenas quando um
  proxy confiável ficar na frente do Front Door e o Shieldon ler o endereço
  que ele encaminha.
- Regras do Application Gateway comparam `RemoteAddr`, o endereço da
  conexão, e seu `IPMatch` aceita apenas IPv4; banimentos IPv6 ficam de
  fora como não suportados.
- As referências do Front Door não informam se `IPMatch` aceita IPv6,
  portanto banimentos IPv6 ficam de fora lá também, a menos que
  `azure_ipv6` esteja definido; teste na sua política antes de ativá-lo,
  pois uma escrita recusada interrompe também os banimentos IPv4.

Limites: 100 regras personalizadas por política em ambos, compartilhadas
com as suas próprias regras; 600 faixas de IP por regra personalizada
(Front Door) e 540 por condição de correspondência no Application Gateway
(600 com CRS 3.2 ou DRS). `azure_values_per_rule` é 600 no Front Door e 540
no Application Gateway por padrão (no máximo 600), e as prioridades do
Application Gateway vão de 1 a 100. O provedor se recusa a gravar mais de
`azure_max_rules` x `azure_values_per_rule` entradas (6.000 ou 5.400 por
padrão); mantenha `max_entries` dentro disso.

## O IP real do cliente atrás de uma borda {#the-real-client-ip-behind-an-edge}

Atrás de uma borda, a conexão vem da borda: todo banimento recairia sobre o
endereço da borda. Construa os visitantes com `VisitorFactory.for_edge()` e
passe-o ao middleware. O Shieldon então lê o cliente a partir do cabeçalho
da borda, somente quando a conexão vier das faixas publicadas da borda (ou
dos `proxies` que você listar, como o seu próprio balanceador de carga
entre a borda e o servidor), percorrendo `X-Forwarded-For` da direita para
a esquerda. Uma borda por vez: as bordas enviam cabeçalhos diferentes.

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.edge_ranges import EdgeRanges
from shieldon.http.visitor_factory import VisitorFactory
from shieldon.middleware import AsgiMiddleware

visitors = VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE, proxies=["10.0.0.0/8"])
app = AsgiMiddleware(app, guard, visitors)

# With ranges refreshed into a directory of your own (below):
visitors = VisitorFactory.for_edge(
    TrustedEdge.CLOUDFLARE, EdgeRanges.load(TrustedEdge.CLOUDFLARE, "/var/lib/myapp/edge-ranges")
)
```

| Borda | Cabeçalho | Faixas confiáveis |
|---|---|---|
| `TrustedEdge.CLOUDFLARE` | `CF-Connecting-IP` | Faixas de IP da Cloudflare |
| `TrustedEdge.AWS` | `X-Forwarded-For` | Servidores voltados à origem do CloudFront (`CLOUDFRONT_ORIGIN_FACING`) |
| `TrustedEdge.GOOGLE` | `X-Forwarded-For`, menos o endereço do próprio balanceador de carga | `130.211.0.0/22`, `35.191.0.0/16`, `2600:2d00:1:1::/64` |
| `TrustedEdge.AZURE` | `X-Azure-SocketIP` | a tag de serviço `AzureFrontDoor.Backend` |

- O balanceador de carga do Google acrescenta `client, load-balancer` a
  `X-Forwarded-For`, portanto a factory pula uma entrada após cada salto
  vindo das faixas do Google, e somente então.
- `X-Azure-SocketIP` é o endereço que as regras `SocketAddr` do Front Door
  comparam; o cabeçalho `X-Azure-ClientIP`, gravável pelo cliente, nunca é
  lido.
- Um Application Load Balancer da AWS não possui faixas publicadas:
  adicione as sub-redes dele a `proxies`. Atrás do CloudFront e de um ALB,
  a factory confia em ambos.
- As faixas acompanham o Shieldon, com a respectiva data de publicação, e
  nunca são buscadas durante uma requisição. Para usar faixas mais
  recentes, busque a lista da Cloudflare ou da AWS (`EdgeRanges.SOURCES`)
  em um job semanal, faça o parse com `EdgeRanges.parse(edge, body)` e
  salve com `EdgeRanges.write(edge, ranges, updated, source, directory)`; o
  arquivo de tags de serviço do Azure muda toda semana e é baixado
  manualmente (`EdgeRanges.AZURE_DOWNLOAD`). `EdgeRanges.load(edge, directory)`
  prefere esse arquivo aos dados embutidos. O Google documenta suas faixas
  apenas em texto, portanto elas mudam junto com uma versão do Shieldon.

```python
from datetime import UTC, datetime

from shieldon.http_client.message import HttpRequest

edge = TrustedEdge.CLOUDFLARE
response = UrllibClient(timeout=10).send(HttpRequest("GET", EdgeRanges.SOURCES[edge.value]))
ranges = EdgeRanges.parse(edge, response.body.decode())
EdgeRanges.write(
    edge, ranges, datetime.now(UTC).date().isoformat(), EdgeRanges.SOURCES[edge.value], "/var/lib/myapp/edge-ranges"
)
```

O cabeçalho da borda cobre apenas o próprio `Visitor` do Shieldon:
configure também o tratamento de proxy do seu framework (o `ProxyFix` do
Werkzeug, o `SECURE_PROXY_SSL_HEADER` do Django, o `--forwarded-allow-ips`
do Uvicorn) para o restante da aplicação. Com um balanceador de carga
entre a borda e a sua aplicação, veja
[Executando em vários servidores](several-servers.md#trusted-proxies-behind-a-load-balancer-and-an-edge).

## Veja também {#see-also}

- [fail2ban](fail2ban.md): bloqueio em um único servidor acessado
  diretamente, sem uma borda.
- [Banimentos, permissões e a limpeza](actions.md): os banimentos que são
  enviados.
