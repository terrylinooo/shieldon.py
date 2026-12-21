# Documentação do Shieldon for Python

Os guias para instalar, configurar e operar o Shieldon for Python, um
firewall de aplicação web para qualquer aplicação web Python, com middleware
ASGI e WSGI. Comece por [Instalação](installation.md) e
[Como funciona](how-it-works.md); os demais podem ser lidos em qualquer ordem. A
página inicial do projeto é o [README](../../../README.md).

Este pacote é o port do [Shieldon](https://github.com/terrylinooo/shieldon)
3.x Core, o pacote PHP, com as mesmas regras de detecção, padrões, tabelas
armazenadas e formatos de dados. As páginas de Laravel do pacote PHP (o painel
administrativo, a API REST, o servidor MCP, os comandos Artisan) não têm
equivalente em Python: aqui você monta o firewall em código e o altera em tempo
de execução com [ações](actions.md) e [configurações em tempo de execução](configuration.md#run-time-settings).

## Primeiros passos {#getting-started}

| Documento | O que aborda |
|---|---|
| [Instalação](installation.md) | Requisitos, o pacote, as tabelas, a montagem do firewall, o endereço do cliente atrás de um CDN ou balanceador de carga, a limpeza agendada, atualização do Shieldon. |
| [Como funciona](how-it-works.md) | Os termos, as camadas, o pipeline de inspeção, veredictos, regras, filtros e banimentos. |
| [Configuração](configuration.md) | As opções de cada estágio, configurações em tempo de execução e as páginas que os visitantes veem. |
| [Middleware e frameworks](middleware.md) | O que os middlewares ASGI e WSGI respondem e as receitas para Django, Flask, FastAPI, Starlette, Litestar, Quart, Falcon, Pyramid, Bottle, Sanic e aiohttp. |

## Proteção {#protection}

| Documento | O que aborda |
|---|---|
| [Componentes de regras](rule-components.md) | Ordenação e ativação dos estágios, a verificação de ordem, componentes criados a partir de dados, teste de uma requisição. |
| [Honeypot](honeypot.md) | URLs chamariz ocultas no seu JavaScript que banem quem requisitar uma delas. |
| [Sondas de scanner](scanner-probes.md) | Negação dos caminhos que scanners de vulnerabilidade tentam acessar e banimento de quem insiste. |
| [Banir requisições feitas para outros sites](cross-site-bans.md) | Por que uma requisição que um navegador fez para outro site não é banida por padrão e a opção que a bane. |
| [O cookie JavaScript](javascript-cookie.md) | Desafiar clientes que não executam JavaScript e manter clientes AJAX e de API funcionando. |
| [Drivers de CAPTCHA](captcha.md) | Imagem, prova de trabalho, quebra-cabeça deslizante, reCAPTCHA e Turnstile: o que cada um comprova e quanto custa. |

## Operações {#operations}

| Documento | O que aborda |
|---|---|
| [Banimentos, permissões e a limpeza](actions.md) | Banir e permitir endereços a partir do seu código e remover o que expirou. |
| [Armazenamento](storage.md) | Os armazenamentos SQL em SQLite, MySQL, MariaDB ou PostgreSQL, os armazenamentos de contadores e as tabelas. |
| [Alertas](alerts.md) | Alertas de banimento por Slack, Discord e Telegram, e a proteção contra enxurrada de alertas. |
| [Firewalls de borda](edge-firewalls.md) | Envio de banimentos permanentes para Cloudflare, AWS WAF, Google Cloud Armor ou Azure WAF, e leitura do endereço do cliente atrás de uma borda. |
| [Bloqueio no servidor com fail2ban](fail2ban.md) | Descarte de endereços banidos em um único servidor acessado diretamente. |
| [Execução em vários servidores](several-servers.md) | Qual estado fica onde e o que cada servidor deve compartilhar. |
| [Limitações conhecidas](known-limitations.md) | Compromissos que é bom conhecer. |

## Extensão {#extending}

| Documento | O que aborda |
|---|---|
| [Extensão](extending.md) | Estágios, drivers de CAPTCHA, armazenamentos e configurações personalizados. |

## Para contribuidores {#for-contributors}

[PORTING.md](../../../PORTING.md) explica como este port acompanha o código-fonte
PHP e lista cada diferença intencional.
[CHANGELOG.md](../../../CHANGELOG.md) lista as alterações por versão.
