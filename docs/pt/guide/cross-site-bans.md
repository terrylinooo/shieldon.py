# Banir requisições feitas para outros sites

[Toda a documentação](README.md)

O [honeypot](honeypot.md) e as [sondas de scanner](scanner-probes.md)
banem um cliente por requisitar uma URL que nenhum visitante do seu site
acessa. Esta página explica por que uma requisição que um navegador fez para
outro site é negada, mas não banida, por padrão, o que a opção que também bane
essas requisições captura e quanto ela custa.

## O risco {#the-risk}

As duas URLs são públicas, então qualquer pessoa pode colocar uma delas em uma
página: um `<img src="https://your-site/.env">` em um fórum faz o navegador de
cada leitor requisitá-la, a partir do endereço do próprio leitor. Banir essas
requisições permitiria que qualquer página banisse os seus visitantes.

## O que os navegadores enviam {#what-browsers-send}

Os navegadores informam de onde vem uma requisição em `Sec-Fetch-Site`:

| Valor | Requisição |
|---|---|
| `same-origin` | Das suas próprias páginas. |
| `none` | Um endereço digitado ou um favorito. |
| `same-site` | De outra origem do mesmo site (um subdomínio irmão). |
| `cross-site` | De qualquer outro site. |

Por padrão, uma requisição feita para outro site ou origem (`cross-site` ou
`same-site`) é negada, mas não bane ninguém. Cada estágio tem uma opção para
banir também essas requisições, ambas desativadas por padrão:

```python
from shieldon.honeypot.trap_file import TrapFile
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue

honeypot = HoneypotRule(TrapFile("/srv/myapp/shieldon-honeypot.json"), ban_cross_site=True)
probes = ProbeRule(ProbeCatalogue(DefaultCatalogue.groups()), ban_cross_site=False)
```

As configurações em tempo de execução `honeypot.ban_cross_site` e
`probes.ban_cross_site` contêm as mesmas opções; veja
[Configuração](configuration.md#run-time-settings).

## A opção {#the-switch}

- **Desativada** (o padrão): ninguém consegue fazer seus visitantes serem
  banidos incorporando a URL. O cabeçalho, porém, é a palavra do cliente,
  então um scanner que envia `Sec-Fetch-Site: cross-site` em toda requisição
  é negado a cada vez e nunca é banido.
- **Ativada**: esses scanners são banidos, assim como qualquer visitante cujo
  navegador tenha sido levado por uma página a requisitar a URL (uma imagem,
  um ping de link, um prefetch, um link seguido), em qualquer site, enquanto
  essa página continuar no ar.

A opção captura apenas um scanner ingênuo que forja `cross-site`. Um scanner
que envia o mesmo que um endereço digitado envia (`Sec-Fetch-Site: none` com
`Sec-Fetch-Dest: document`) é negado a cada vez, mas nunca é banido,
qualquer que seja o valor da opção: uma pessoa que cola a URL envia os mesmos
cabeçalhos.

## Por que há duas opções {#why-there-are-two-switches}

As opções são separadas porque os riscos também são. Um caminho de sonda é
conhecido por todos, então qualquer página pode incorporar um. Uma armadilha do
honeypot fica oculta nos seus scripts, e uma página precisa primeiro ler o seu
bundle para encontrar uma; ativar a opção do honeypot custa menos. Deixe a
opção das sondas desativada, a menos que esses scanners incomodem você mais do
que esse risco.

Um navegador antigo demais para enviar `Sec-Fetch-*` (Safari anterior a 2023) é
banido de qualquer forma, como um scanner.

## Veja também {#see-also}

- [Honeypot](honeypot.md#hits-that-do-not-ban): os outros acessos que o
  honeypot nega sem banir.
- [Sondas de scanner](scanner-probes.md#hits-that-do-not-ban).
