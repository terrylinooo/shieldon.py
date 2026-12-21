# Limitaciones conocidas

[Toda la documentación](README.md)

Lo que Shieldon for Python no hace, o hace con una contrapartida que
conviene conocer antes de depender de ello.

- **Los bloqueos son por dirección; los recuentos, por red.** Los bloqueos
  temporales y la escalada se aplican por dirección IP, mientras que los
  filtros cuentan a los clientes IPv6 por `/64` (`ipv6_prefix`). Un cliente
  que rote direcciones dentro de su `/64` vuelve a hacer saltar los filtros
  de inmediato, ya que el recuento es compartido, pero cada nueva dirección
  recibe su propio bloqueo. Asociar los bloqueos a la red también
  bloquearía a todos los que la comparten, y un bloqueo permanente sobre un
  `/64` es demasiado drástico para ser el comportamiento por defecto.
- **El cortafuegos falla de forma cerrada (fail-closed).** Si la base de
  datos está caída, las peticiones que pasan por el middleware fallan en
  lugar de pasar sin comprobación (consulte
  [Instalación](installation.md#create-the-tables)).
- **El núcleo es síncrono.** Los almacenes y las consultas DNS son
  bloqueantes. El middleware ASGI ejecuta el cortafuegos en un hilo worker
  (`asyncio.to_thread`), de modo que el bucle de eventos nunca espera, pero
  cada petición ocupa un hilo del ejecutor por defecto mientras se
  inspecciona.
- **Las consultas DNS bloquean un worker.** Las reglas de rastreador de
  confianza y rDNS bloquean un hilo hasta que el resolvedor responde. Los
  rastreadores de confianza racionan sus consultas; mantenga corto el
  tiempo de espera del resolvedor (por ejemplo,
  `options timeout:1 attempts:1` en `/etc/resolv.conf`, o un resolvedor
  local con caché), y entregue a `RdnsRule` un `CachedResolver`.
- **El upsert de MySQL usa `VALUES(column)`**, obsoleto desde MySQL 8.0.20
  pero todavía admitido, para que MariaDB y MySQL 5.7 sigan funcionando.
- **No hay panel de administración, API REST ni servidor MCP.** Forman
  parte de la integración con Laravel del paquete PHP. La versión para
  Python incluye las acciones, consultas y comprobaciones en las que se
  apoyan (`BanIp`, `UpdateSettings`, `ArrangePipeline`, `OrderJudge`,
  `PipelineTrial`, `Dashboard`), para que construya su propia página de
  administración.
- **No hay límite de frecuencia en el formulario de desafío.** El
  middleware no puede añadir una limitación delante de
  `/shieldon/challenge` como hace la ruta del paquete PHP; colóquela en su
  proxy (consulte [Controladores de CAPTCHA](captcha.md#the-challenge-form)).
- **Los componentes** no pueden leer la cadena de consulta ni el cuerpo
  (un `Visitor` no almacena ninguno de los dos).
- **Shieldon nunca modifica el cortafuegos propio del servidor.** Su
  aplicación web no debe ejecutarse como root, así que nftables e iptables
  se dejan intactos por diseño. Para descartar clientes bloqueados antes de
  que se ejecute Python, use los
  [cortafuegos perimetrales](edge-firewalls.md), o [fail2ban](fail2ban.md)
  en un único servidor al que se accede directamente.

## Véase también {#see-also}

- [PORTING.md](../../../PORTING.md): cada diferencia deliberada respecto al
  paquete PHP.
- [CHANGELOG.md](../../../CHANGELOG.md).
