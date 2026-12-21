# Sondas de scanner

[Toda a documentação](README.md)

Scanners de vulnerabilidade tentam os mesmos caminhos em todo site:
`/.env`, `/.git/config`, `/wp-login.php`, `/phpmyadmin/`, `/backup.sql`,
`/vendor/phpunit/.../eval-stdin.php`, o nome de uma web shell. O estágio
`ProbeRule` nega essas requisições e bane o cliente que continua tentando.
Esta página aborda o banimento, o catálogo de caminhos, como escolher
grupos e escrever padrões, e por que suas próprias rotas sempre vencem.

## O que faz {#what-it-does}

`ProbeRule` nega uma requisição para um caminho de sonda, com qualquer
método, com o motivo `scan_probe`, e bane o cliente assim que ele tiver
feito `ban_after` requisições desse tipo dentro de `ban_window` segundos (3
em 10 minutos por padrão) por `ban_seconds` (um dia; `None` em definitivo,
o que também o envia aos [firewalls de borda](edge-firewalls.md)). Cada
sonda é negada de qualquer forma: a contagem apenas poupa uma pessoa que
seguiu um único link antigo, enquanto um scanner tenta dezenas.

- A contagem é mantida no armazenamento de contadores que você passa ao
  `RequestedBans`, portanto é compartilhada pelos seus servidores quando o
  armazenamento também for. Sem um armazenamento de contadores,
  `RequestedBans` bane já na primeira sonda.
- Ele soma a janela atual e a anterior, de modo que um scanner espaçando
  suas sondas até a borda da janela ainda seja contado.
- Ele conta um cliente IPv6 pela sua rede (`ipv6_prefix`, /64 por padrão),
  como faz o filtro de frequência; cada endereço capturado pela contagem é
  banido.
- O banimento é [alertado](alerts.md) como `probe_ban`; deixe-o fora dos
  `kinds` dos alertas em um site público, pois sondas são o ruído de fundo
  de qualquer site público.

O middleware vê toda requisição, então toda sonda chega ao estágio,
independentemente das suas rotas.

![Como uma sonda de scanner chega ao firewall: o middleware vê toda requisição antes do seu roteador; o estágio de sondas de scanner compara o caminho com o catálogo, deixa passar um caminho que sua aplicação serve (AppRoutes) e nega os demais com um 403 registrado como scan_probe, banindo o endereço por um dia na terceira sonda em 10 minutos.](../../images/probes.svg)

## O catálogo {#the-catalogue}

Os caminhos vêm em grupos, mantidos em
`shieldon.probes.default_catalogue.DefaultCatalogue` e atualizados com o
pacote:

| Grupo | Exemplos |
|---|---|
| `dotfiles` | `.env`, `.env.*`, `.git/`, `.svn/`, `.aws/`, `.ssh/`, `.htpasswd`, `.DS_Store`, `.idea/`, em qualquer profundidade |
| `wordpress` | `wp-login.php`, `xmlrpc.php`, `wp-config*`, `wp-admin/`, `wp-includes/`, `wp-content/plugins/` (não `wp-content/uploads`) |
| `db_admin` | `phpmyadmin*/`, `adminer*.php` em qualquer profundidade; `/pma/`, `/adminer/` a partir da raiz |
| `server_info` | `phpinfo.php`, `info.php`, `server-status` |
| `cms` | caminhos de Drupal, Joomla, Magento, TYPO3 e outros CMS |
| `frameworks` | `_ignition/`, `telescope/`, `horizon/`, `_debugbar/`, `vendor/phpunit/`; `/actuator/` a partir da raiz |
| `config_files` | `config.json`, `config.php.bak`, `web.config`, `docker-compose.yml`, `appsettings.json` |
| `backups` | `*.sql` e seus arquivos compactados, `backup.zip`, `site.tar.gz` e outras cópias de editor; `/backup/`, `/backups/` a partir da raiz |
| `webshells` | `shell*.php`, `c99.php`, `wso*.php`, `alfa*.php` |
| `devices` | caminhos de roteadores, gateways VPN, Exchange, Tomcat, WebLogic e Solr |
| `php_files` | qualquer URL `.php`, `.asp`, `.aspx` ou `.jsp`; desativado por padrão |

Um padrão que é uma palavra comum (`backups`, `adminer`, `actuator`)
corresponde apenas a partir da raiz, então `/settings/backups` continua
sendo seu. Um site em Python não serve nenhum arquivo `.php`, então ativar
`php_files` costuma ser seguro nele, e captura toda sonda PHP que os outros
grupos não nomeiam.

## Escolhendo grupos e padrões {#choosing-groups-and-patterns}

`DefaultCatalogue.groups()` retorna os grupos incluídos sem aqueles
desativados por padrão (`DefaultCatalogue.OFF`, que é `php_files`); em vez
disso, passe os nomes a deixar de fora. `ProbeCatalogue` recebe os grupos
na ordem em que são testados, e as exceções: caminhos que nunca são sondas,
como aqueles que seu servidor web serve sem a aplicação, ou costumava
servir (um site que migrou do WordPress mantém links antigos para
`/wp-content/...`).

```python
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.rules.requested_bans import RequestedBans

probes = ProbeCatalogue(
    {
        "custom": ["/old-admin/"],  # your own patterns, tried first
        **DefaultCatalogue.groups(off=["devices"]),  # every group but devices, php_files on
    },
    exceptions=["/blog/wp-content/"],
)

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock),
        # A ban of a day at the third probe within 10 minutes.
        ProbeRule(probes, ban_seconds=86400, ban_after=3, ban_window=600),
        # ...
    ]
)

firewall = Firewall(
    pipeline,
    # The counter store counts the probes before the ban, an IPv6 client by its /64.
    requested_bans=RequestedBans(rules, clock, counters, ipv6_prefix=64),
)

print(probes.find("/api/.env"))  # which group and pattern take a path, or None
```

Construa o catálogo uma única vez, na inicialização: é nesse momento que
ele compila seus padrões. `probes.find(path)` informa qual padrão captura
um caminho, o testador que o painel PHP oferece. Ele recebe o caminho como
o estágio o vê, decodificado e resolvido (`/.env`, não `/%2eenv`); para o
caminho bruto de uma requisição, passe o `visitor.normalized_path` do
visitante. As configurações de tempo de execução `probes.disabled_groups`,
`probes.enabled_groups`, `probes.patterns`, `probes.exceptions` e as chaves
do banimento guardam as mesmas escolhas, caso você queira permitir que um
administrador as altere; consulte
[Configuração](configuration.md#run-time-settings).

## Escrevendo um padrão {#writing-a-pattern}

Um padrão é escrito da mesma forma que os do catálogo, sem expressão
regular:

| Padrão | Corresponde a |
|---|---|
| `/wp-login.php` | Esse caminho, a partir da raiz. |
| `/wp-admin/` | Uma `/` final: o caminho e tudo abaixo dele. |
| `/*.sql` | `*` representa quaisquer caracteres dentro de um segmento. |
| `**/.env` | Um primeiro segmento `**` corresponde em qualquer profundidade: `/.env`, `/api/.env` e `/django/core/.env` igualmente. |

Maiúsculas e minúsculas são ignoradas. Um padrão precisa de pelo menos 3
caracteres além de `*` e `/`, e no máximo 8 asteriscos, para que nenhum
possa capturar todos os caminhos; um que não se encaixe levanta
`InvalidProbePattern`. Um padrão não pode terminar um segmento com ponto,
pois nenhum caminho comparado o mantém.

Os caminhos são comparados decodificados e resolvidos, com `\` lido como
`/`, cada segmento cortado em um byte NUL e sem pontos ou espaços finais,
de modo que `/%2eenv`, `//.env`, `/x/../.env`, `/.ENV` e `/.env.` são todos
`/.env`.

## Uma rota da sua aplicação sempre vence {#a-route-of-your-app-always-wins}

Um caminho que sua aplicação serve nunca é uma sonda, digam o que disserem
os padrões: uma aplicação que serve `/info.php` o mantém. Passe ao
`ProbeRule` suas rotas como um `AppRoutes`, um objeto com um único método,
`answering(visitor)`, que retorna a rota que serve o caminho do visitante
ou `None`. `StaticAppRoutes` recebe uma lista de caminhos, escritos como
padrões:

```python
from shieldon.probes.static_app_routes import StaticAppRoutes

stage = ProbeRule(probes, routes=StaticAppRoutes(["/info.php", "/admin/", "**/status.json"]))
```

Ou consulte o roteador do seu framework. Um `AppRoutes` não deve levantar
exceção e não deve contar uma rota que responde a qualquer coisa (uma
catch-all como `/<path:anything>`, um fallback): elas tornariam todo
caminho seu.

```python
from shieldon.inspection.visitor import Visitor
from werkzeug.exceptions import HTTPException

from myproject.app import app  # a Flask app


class FlaskRoutes:
    """The Flask route that serves a visitor's path, catch-alls left out."""

    def answering(self, visitor: Visitor) -> str | None:
        adapter = app.url_map.bind("localhost")
        try:
            endpoint, _ = adapter.match(visitor.normalized_path, method=visitor.method)
        except HTTPException:
            return None
        return None if endpoint == "catch_all" else endpoint


stage = ProbeRule(probes, routes=FlaskRoutes())
```

O estágio consulta apenas caminhos que algum padrão captura, então o
roteador não é consultado em requisições comuns. Sem `routes`, apenas as
exceções dizem quais caminhos são seus.

### Single-page apps e rotas catch-all {#single-page-apps-and-catch-all-routes}

Uma single-page app, ou uma rota catch-all, envia todo caminho para um
único handler, portanto nenhum caminho de sonda jamais é "seu", e o
estágio nega cada um antes que o handler seja executado. Se o seu
front-end roteia um caminho listado por um padrão (uma página `/backups`,
uma tela `/adminer`), adicione-o às exceções ou desative o grupo dele;
`probes.find()` informa qual padrão captura um caminho.

## Acertos que não banem {#hits-that-do-not-ban}

O restante funciona como no [honeypot](honeypot.md#hits-that-do-not-ban):

- Um endereço interno é negado, mas nunca banido.
- Um banimento manual permanece como está.
- Um cliente que reivindica o user agent de um rastreador confiável (um
  dos `crawlers` que você passa) sem ser verificado é banido por no máximo
  10 minutos.
- Uma requisição de navegador feita para outro site (um `<img>` na página
  de alguém apontando para `/.env`) é negada, mas não banida, a menos que
  você passe `ban_cross_site=True`; consulte
  [Banir requisições feitas para outros sites](cross-site-bans.md) para ver
  o que essa opção captura e o que não captura.

Mantenha o estágio abaixo da regra de IP, das regras armazenadas e dos
rastreadores confiáveis; permita seus próprios scanners de segurança antes
de apontá-los para o site. Uma página em cache à frente da aplicação (um
CDN, um arquivo estático servido pelo servidor web) nunca chega ao Python;
tampouco uma sonda respondida pelo próprio servidor web, como
`/.git/config` sob uma regra que nega dotfiles.

## Veja também {#see-also}

- [Honeypot](honeypot.md).
- [Banir requisições feitas para outros sites](cross-site-bans.md).
- [Componentes de regras](rule-components.md#try-a-request): testando um
  caminho contra o pipeline.
