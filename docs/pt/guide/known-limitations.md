# Limitações conhecidas

[Toda a documentação](README.md)

O que o Shieldon para Python não faz, ou faz com uma concessão que você
deve conhecer antes de depender dele.

- **Banimentos são por endereço, contagens são por rede.** Banimentos
  temporários e escalonamento são por endereço IP, enquanto os filtros
  contam clientes IPv6 por `/64` (`ipv6_prefix`). Um cliente que alterna
  endereços dentro do seu `/64` dispara os filtros de novo imediatamente,
  já que a contagem é compartilhada, mas cada novo endereço recebe o seu
  próprio banimento. Vincular os banimentos à rede também baniria todos
  que a compartilham, e um banimento permanente sobre um `/64` é drástico
  demais para ser o padrão.
- **O firewall falha fechado.** Se o banco de dados estiver fora do ar, as
  requisições que passam pelo middleware falham em vez de passar sem
  verificação (veja [Instalação](installation.md#create-the-tables)).
- **O núcleo é síncrono.** Os armazenamentos e as consultas DNS bloqueiam.
  O middleware ASGI executa o firewall em uma thread worker
  (`asyncio.to_thread`), de modo que o event loop nunca espera, mas cada
  requisição ocupa uma thread do executor padrão enquanto é inspecionada.
- **Consultas DNS bloqueiam um worker.** As regras de rastreadores
  confiáveis e de rDNS bloqueiam uma thread até o resolvedor responder. Os
  rastreadores confiáveis racionam suas consultas; mantenha curto o timeout
  do resolvedor (por exemplo `options timeout:1 attempts:1` em
  `/etc/resolv.conf`, ou um resolvedor local com cache) e passe um
  `CachedResolver` ao `RdnsRule`.
- **O upsert do MySQL usa `VALUES(column)`**, obsoleto desde o MySQL 8.0.20
  mas ainda suportado, para que o MariaDB e o MySQL 5.7 continuem
  funcionando.
- **Sem painel de administração, API REST ou servidor MCP.** Esses fazem
  parte da integração do pacote PHP com o Laravel. A versão em Python
  inclui as ações, consultas e verificações sobre as quais eles se apoiam
  (`BanIp`, `UpdateSettings`, `ArrangePipeline`, `OrderJudge`,
  `PipelineTrial`, `Dashboard`), para uma página de administração própria.
- **Sem limite de taxa no formulário de desafio.** O middleware não
  consegue adicionar um throttle na frente de `/shieldon/challenge` como a
  rota do pacote PHP faz; coloque um no seu proxy (veja
  [Drivers de CAPTCHA](captcha.md#the-challenge-form)).
- **Componentes** não conseguem ler a query string nem o corpo (um
  `Visitor` não guarda nenhum dos dois).
- **O Shieldon nunca altera o firewall do próprio servidor.** A sua
  aplicação web não deve rodar como root, portanto o nftables e o iptables
  ficam intocados por design. Para descartar clientes banidos antes que o
  Python seja executado, use os [firewalls de borda](edge-firewalls.md), ou
  o [fail2ban](fail2ban.md) em um único servidor acessado diretamente.

## Veja também {#see-also}

- [PORTING.md](../../../PORTING.md): todas as diferenças deliberadas em
  relação ao pacote PHP.
- [CHANGELOG.md](../../../CHANGELOG.md).
