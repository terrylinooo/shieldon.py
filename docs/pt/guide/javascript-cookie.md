# O cookie JavaScript

[Toda a documentação](README.md)

O `CookieFilter` desafia clientes que não executam JavaScript. Esta página
aborda como ativá-lo, o script que define o cookie, quais requisições o
carregam (AJAX, aplicações de página única, outros hosts, clientes de API) e
o que o filtro não impede.

## Como ativar {#turning-it-on}

1. Adicione o `CookieFilter` ao pipeline, depois do filtro de frequência:

   ```python
   from shieldon.inspection.filters.cookie_filter import CookieFilter

   cookie_filter = CookieFilter(counters, clock, limit=5, window=3600)

   pipeline = InspectionPipeline(
       [
           IpRule(allow=config.IP_ALLOW),
           RuleListRule(rules, clock),
           FrequencyFilter(counters, clock, per_second=5, per_minute=60),
           cookie_filter,
       ]
   )
   ```

2. Imprima o script dele no `<head>` de toda página que o firewall protege,
   antes dos seus próprios scripts. `cookie_filter.script(nonce)` o retorna,
   com o nonce da sua Content-Security-Policy quando você passa um:

   ```python
   head = cookie_filter.script()  # or cookie_filter.script(csp_nonce)
   ```

   É um único script inline, que define o cookie por 30 dias:

   ```html
   <script>document.cookie="ssjd=1; path=/; max-age=2592000; SameSite=Lax"+(location.protocol==="https:"?"; Secure":"");</script>
   ```

   Em um template, renderize a string sem escape (`{{ cookie_script|safe }}`
   no Jinja e no Django, `Markup(...)` no Flask).

Depois disso, o navegador envia o cookie em toda requisição para o mesmo host,
incluindo as chamadas `fetch` e XHR feitas pela página, então elas passam. As
requisições sem o cookie são contadas por cliente: `limit` delas (5) dentro de
`window` segundos (uma hora) passam, já que uma primeira visita ainda não tem o
cookie; a seguinte é desafiada, e o cliente é banido como qualquer outro
visitante desafiado.

## AJAX e APIs {#ajax-and-apis}

O que importa é se o cliente executou o script, e não se a requisição é AJAX:

| Requisição | Tem o cookie? |
|---|---|
| `fetch` / XHR / htmx a partir de uma página que imprimiu o script | Sim, no mesmo host. |
| Uma aplicação de página única cujo HTML não é renderizado pela sua aplicação Python, no mesmo host | Somente se a própria aplicação definir o cookie (veja abaixo). |
| Um front-end em outro host (`app.example.com` chamando `api.example.com`) | Não: o cookie é definido apenas para o host da página. |
| curl, aplicativos móveis, webhooks, outros servidores, clientes de API | Não. |

Clientes sem o cookie são desafiados depois de `limit` requisições, e um
cliente de API não consegue resolver o desafio. Portanto, mantenha as rotas
desses clientes fora do middleware do firewall: envolva apenas a parte do seu
site que serve páginas e monte a API ao lado dela (veja
[Pontos de montagem](middleware.md#mount-points)). Os estágios se aplicam a
toda requisição que o middleware vê, então o filtro não pode ser desativado só
para algumas rotas.

## Um front-end não renderizado pela sua aplicação {#a-front-end-not-rendered-by-your-app}

Um front-end que a sua aplicação Python não renderiza define o mesmo cookie
antes da primeira requisição, com o `name` e o `value` que você passou ao
filtro:

```js
document.cookie = 'ssjd=1; path=/; max-age=2592000; SameSite=Lax' + (location.protocol === 'https:' ? '; Secure' : '');
```

## O que ele não impede {#what-it-does-not-stop}

O cookie não carrega nenhum segredo e não pode ser `HttpOnly`, já que é o
JavaScript que o grava. Um bot que o define manualmente passa: o filtro só
elimina os clientes que não executam nenhum script, e o filtro de frequência
continua contando todo mundo.

## Veja também {#see-also}

- [Como funciona](how-it-works.md#filters): os outros filtros.
- [Drivers de CAPTCHA](captcha.md): o que um cliente desafiado vê.
