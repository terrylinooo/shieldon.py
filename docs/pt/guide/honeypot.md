# Honeypot

[Toda a documentação](README.md)

Scanners extraem endpoints de API dos scripts de um site e os testam. O
honeypot dá a eles alguns para encontrar: URLs chamariz que parecem
endpoints de pagamento, pedido e conta, ocultas no seu JavaScript compilado,
que nenhuma pessoa jamais requisita. Esta página aborda o que acontece
quando uma é requisitada, as requisições que são negadas sem banimento,
como configurar as armadilhas e como mantê-las funcionando.

![O honeypot: TrapGenerator grava caminhos chamariz em shieldon-honeypot.json; o build do seu front-end os grava no JavaScript compilado; um scanner que requisita um chamariz chega ao middleware e é negado e banido, enquanto uma requisição cross-site de navegador é negada, mas não banida por padrão.](../../images/honeypot.svg)

## O que uma armadilha faz {#what-a-trap-does}

Uma requisição para uma armadilha, com qualquer método, é negada e o
endereço é banido por `ban_seconds` (um dia; `None` em definitivo, o que
também o envia aos [firewalls de borda](edge-firewalls.md); um banimento
que expira permanece na aplicação). Ela recebe o motivo `honeypot` e é
[alertada](alerts.md) como `honeypot_ban`. O estágio apenas solicita o
banimento: dê ao `Firewall` um `RequestedBans` para armazená-lo.

## Acertos que não banem {#hits-that-do-not-ban}

Alguns acertos são negados sem banimento, para que ninguém possa voltar o
honeypot contra os seus próprios visitantes:

- A requisição de um navegador que não é o próprio script do site fazendo
  fetch: somente `Sec-Fetch-Site` `same-origin` (ou `none`),
  `Sec-Fetch-Dest` `empty`, `Sec-Fetch-Mode` `cors` (ou `same-origin`) e
  ausência de `Sec-Purpose` são banidos. Um `<img>` em outro site
  apontando para uma armadilha, um link para uma delas e um `<a ping>` ou
  `<link rel=prefetch>` em HTML publicado pelos seus usuários não banem
  ninguém. Uma requisição sem nenhum desses cabeçalhos (scanners, scripts,
  clientes de linha de comando) é banida, a menos que envie `Sec-Purpose`
  (um prefetch ou prerender).

  Os cabeçalhos são a palavra do cliente: um scanner que envia
  `Sec-Fetch-Site: cross-site` em toda requisição escapa do banimento.
  Cada requisição dele a uma armadilha continua sendo negada, mas seu
  endereço não é banido para o restante do site. Para bani-lo mesmo assim,
  passe `ban_cross_site=True`: uma requisição que informa
  `Sec-Fetch-Site: cross-site` ou `same-site` passa então a banir
  independentemente do que digam seus outros cabeçalhos. O preço é o
  ataque que o padrão evita: qualquer página que seus visitantes abrirem
  pode então colocar uma armadilha em um `<img>` e fazer com que sejam
  banidos. Uma armadilha fica oculta nos seus scripts, então uma página
  precisa ler o seu bundle para encontrar uma; consulte
  [Banir requisições feitas para outros sites](cross-site-bans.md).
- Um endereço interno (loopback, privado, CGNAT). Atrás de um proxy no
  qual a `VisitorFactory` não confia, todo cliente se parece com o proxy;
  bani-lo baniria todo mundo. Confie primeiro nos seus proxies; consulte
  [Instalação](installation.md#behind-a-cdn-or-a-load-balancer).

## Configurando {#setting-it-up}

1. Gere o arquivo de armadilhas uma vez e faça commit dele junto com a
   aplicação:

   ```python
   from shieldon.honeypot.trap_file import TrapFile
   from shieldon.honeypot.trap_generator import TrapGenerator

   traps = TrapFile("/srv/myapp/shieldon-honeypot.json")
   # 12 traps around the default keywords (payment, order, paypal, invoice, ...),
   # leaving out any path your app already serves.
   traps.write(TrapGenerator().generate(12, allowed=lambda path: not path.startswith("/api/")))
   # Or your own keywords:
   traps.write(TrapGenerator().generate(20, ["paypal", "invoice"]))
   ```

   Isso grava caminhos como `/api/v2/payments/paypal/capture/8f3a1c` ou
   `/billing/invoices/2210984/pdf`, com um nome para cada um
   (`paymentsPaypalCapture`). `allowed` diz se um caminho pode ser usado:
   recuse os caminhos que sua aplicação serve, e o gerador cria outro.

2. Coloque os caminhos no seu JavaScript compilado, onde os scanners
   procuram e nenhuma página os chama. O arquivo é JSON simples; leia-o no
   seu build e grave um módulo que o seu bundle importe, como um mapa de
   endpoints:

   ```python
   import json
   from pathlib import Path

   trap_set = traps.load()  # None when the file is missing or unusable
   endpoints = {trap.name: trap.path for trap in trap_set.traps}
   Path("/srv/myapp/assets/endpoints.js").write_text(
       "export const endpoints = " + json.dumps(endpoints, indent=2) + ";\n"
   )
   ```

   Importe-o a partir de um script que suas páginas carregam (e faça
   referência a ele, para que o bundler o mantenha), como strings que
   qualquer scanner lendo o script tomaria por endpoints. O código nunca é
   chamado: não requisita nada.

3. Coloque `HoneypotRule` no pipeline abaixo da regra de IP e das regras
   armazenadas, e dê ao `Firewall` um `RequestedBans`:

   ```python
   from shieldon.inspection.rules.honeypot_rule import HoneypotRule
   from shieldon.rules.requested_bans import RequestedBans

   pipeline = InspectionPipeline(
       [
           IpRule(allow=config.IP_ALLOW),
           RuleListRule(rules, clock),
           # None bans for good. No crawler is spared: pass crawlers
           # (TrustedBot.defaults()) only with a TrustedBotRule above that denies impostors.
           HoneypotRule(traps, ban_seconds=86400),
           # ...
       ]
   )

   firewall = Firewall(
       pipeline,
       temporary_bans=TemporaryBans(rules, clock, seconds=3600),
       requested_bans=RequestedBans(rules, clock),
   )
   ```

4. Faça o deploy com o arquivo de armadilhas. O middleware vê toda
   requisição, então uma armadilha chega ao estágio independentemente das
   suas rotas; nenhuma rota é necessária. Em
   [vários servidores](several-servers.md), o arquivo vai junto com cada
   deploy, como o código.

## Gerenciando as armadilhas {#managing-the-traps}

Mantenha um único `TrapFile` por processo: ele lê o arquivo uma vez e
guarda o que leu enquanto o arquivo permanecer o mesmo, de modo que cada
requisição custa um `stat()`. `traps.problem()` informa por que um arquivo
não pode ser usado (ausente, ilegível, não é um conjunto de armadilhas
válido); `traps.load()` nunca levanta exceção, e sem armadilhas o estágio
deixa todos passarem.

Para rotacionar as armadilhas, grave um novo arquivo, recompile o front-end
e faça o deploy de ambos juntos. O estágio lê um novo arquivo na requisição
seguinte. Uma requisição corresponde a uma armadilha independentemente de
maiúsculas e minúsculas e do método, com a query string e uma `/` final
descartadas.

## Onde ele fica na ordem {#where-it-sits-in-the-order}

Mantenha `HoneypotRule` abaixo da regra de IP, das regras armazenadas e dos
rastreadores confiáveis (caso contrário, a
[verificação de ordem](rule-components.md#the-order-check) avisa): um
endereço permitido e um rastreador confiável, que renderiza scripts e pode
seguir uma URL encontrada, o ignoram.

Um cliente que reivindica o user agent de um rastreador (um dos `crawlers`
que você passa) que o estágio de rastreadores confiáveis não pôde verificar
(orçamento de consultas esgotado ou falha de DNS) é banido por no máximo 10
minutos; sem esse estágio acima, nada verifica a alegação, então deixe
`crawlers` vazio e ele será banido como qualquer outro. Um visitante que já
está sob banimento temporário recebe a página de desafio em uma armadilha,
como em qualquer página: o banimento vem após o banimento temporário.
Permita seus próprios monitores e scanners de segurança antes de apontá-los
para o site.

## Veja também {#see-also}

- [Sondas de scanner](scanner-probes.md): o outro estágio que bane por uma
  URL que nenhum visitante solicita.
- [Banir requisições feitas para outros sites](cross-site-bans.md).
