# Bekannte Einschränkungen

[Gesamte Dokumentation](README.md)

Was Shieldon für Python nicht tut oder nur mit einem Kompromiss umsetzt,
den Sie kennen sollten, bevor Sie sich darauf verlassen.

- **Sperren gelten pro Adresse, Zählungen pro Netz.** Temporäre Sperren
  und Eskalation beziehen sich auf die einzelne IP-Adresse, während die
  Filter IPv6-Clients pro `/64` (`ipv6_prefix`) zählen. Ein Client, der
  Adressen innerhalb seines `/64`-Netzes rotiert, löst die Filter sofort
  wieder aus, da der Zähler geteilt wird, aber jede neue Adresse erhält
  eine eigene Sperre. Sperren an das Netz zu knüpfen würde auch alle
  anderen sperren, die es sich teilen, und eine dauerhafte Sperre auf ein
  `/64`-Netz ist als Standard zu grob.
- **Die Firewall arbeitet nach dem Fail-Closed-Prinzip.** Fällt die
  Datenbank aus, schlagen Anfragen durch die Middleware fehl, statt
  ungeprüft durchgelassen zu werden (siehe
  [Installation](installation.md#create-the-tables)).
- **Der Kern ist synchron.** Die Stores und DNS-Abfragen blockieren. Die
  ASGI-Middleware führt die Firewall in einem Worker-Thread aus
  (`asyncio.to_thread`), sodass die Event-Loop niemals wartet, aber jede
  Anfrage belegt während ihrer Prüfung einen Thread des
  Standard-Executors.
- **DNS-Abfragen blockieren einen Worker.** Die Regeln für
  vertrauenswürdige Crawler und rDNS blockieren einen Thread, bis der
  Resolver antwortet. Die vertrauenswürdigen Crawler rationieren ihre
  Abfragen; halten Sie das Timeout des Resolvers kurz (etwa
  `options timeout:1 attempts:1` in `/etc/resolv.conf` oder einen lokalen
  Caching-Resolver), und geben Sie `RdnsRule` einen `CachedResolver`.
- **Das MySQL-Upsert verwendet `VALUES(column)`**, das seit MySQL 8.0.20
  als veraltet gilt, aber weiterhin unterstützt wird, sodass MariaDB und
  MySQL 5.7 weiterhin funktionieren.
- **Kein Admin-Panel, keine REST-API und kein MCP-Server.** Diese gehören
  zur Laravel-Integration des PHP-Pakets. Die Python-Portierung liefert
  die Aktionen, Abfragen und Prüfungen, auf denen sie aufbauen (`BanIp`,
  `UpdateSettings`, `ArrangePipeline`, `OrderJudge`, `PipelineTrial`,
  `Dashboard`), für eine eigene Admin-Seite.
- **Keine Ratenbegrenzung für das Challenge-Formular.** Die Middleware
  kann `/shieldon/challenge` keine Drosselung vorschalten, wie es die
  Route des PHP-Pakets tut; richten Sie eine in Ihrem Proxy ein (siehe
  [CAPTCHA-Treiber](captcha.md#the-challenge-form)).
- **Komponenten** können weder den Query-String noch den Request-Body
  lesen (ein `Visitor` hält keines von beiden).
- **Shieldon verändert niemals die eigene Firewall des Servers.** Ihre
  Webanwendung darf nicht als root laufen, daher bleiben nftables und
  iptables bewusst unberührt. Um gesperrte Clients zu verwerfen, bevor
  Python ausgeführt wird, verwenden Sie die
  [Edge-Firewalls](edge-firewalls.md) oder [fail2ban](fail2ban.md) auf
  einem einzelnen, direkt erreichbaren Server.

## Siehe auch {#see-also}

- [PORTING.md](../../../PORTING.md): jeder bewusste Unterschied zum
  PHP-Paket.
- [CHANGELOG.md](../../../CHANGELOG.md).
