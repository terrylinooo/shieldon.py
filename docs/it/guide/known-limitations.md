# Limitazioni note

[Tutta la documentazione](README.md)

Ciò che Shieldon for Python non fa, oppure fa con un compromesso che è
bene conoscere prima di farvi affidamento.

- **I ban sono per indirizzo, i conteggi per rete.** I ban temporanei e
  l'escalation sono per singolo indirizzo IP, mentre i filtri contano i
  client IPv6 per `/64` (`ipv6_prefix`). Un client che ruota gli
  indirizzi all'interno del proprio `/64` fa scattare di nuovo i filtri
  immediatamente, dato che il conteggio è condiviso, ma ogni nuovo
  indirizzo riceve un proprio ban. Basare i ban sulla rete significherebbe
  bannare anche chiunque la condivida, e un ban permanente su un `/64` è
  troppo drastico per essere un comportamento predefinito.
- **Il firewall fallisce in modalità chiusa.** Se il database non è
  disponibile, le richieste che passano dal middleware falliscono invece
  di proseguire senza controlli (consulta
  [Installazione](installation.md#create-the-tables)).
- **Il core è sincrono.** Gli store e i lookup DNS sono bloccanti. Il
  middleware ASGI esegue il firewall in un thread worker
  (`asyncio.to_thread`), quindi l'event loop non resta mai in attesa, ma
  ogni richiesta occupa un thread dell'executor predefinito mentre viene
  ispezionata.
- **I lookup DNS bloccano un worker.** Le regole dei crawler attendibili
  e rDNS bloccano un thread finché il resolver non risponde. I crawler
  attendibili razionano i propri lookup; mantieni breve il timeout del
  resolver (per esempio `options timeout:1 attempts:1` in
  `/etc/resolv.conf`, oppure un resolver locale con cache) e passa a
  `RdnsRule` un `CachedResolver`.
- **L'upsert MySQL usa `VALUES(column)`**, deprecato da MySQL 8.0.20 ma
  ancora supportato, così MariaDB e MySQL 5.7 continuano a funzionare.
- **Nessun pannello di amministrazione, API REST o server MCP.** Questi
  fanno parte dell'integrazione Laravel del pacchetto PHP. Il port Python
  fornisce le azioni, le query e i controlli su cui si basano (`BanIp`,
  `UpdateSettings`, `ArrangePipeline`, `OrderJudge`, `PipelineTrial`,
  `Dashboard`), per una tua pagina di amministrazione.
- **Nessun rate limit sul modulo di verifica.** Il middleware non può
  aggiungere un throttle davanti a `/shieldon/challenge` come fa la route
  del pacchetto PHP; aggiungine uno nel tuo proxy (consulta
  [Driver CAPTCHA](captcha.md#the-challenge-form)).
- **I componenti** non possono leggere la query string né il body (un
  `Visitor` non contiene né l'una né l'altro).
- **Shieldon non modifica mai il firewall del server stesso.** La tua
  applicazione web non deve essere eseguita come root, quindi nftables e
  iptables vengono lasciati intatti per scelta progettuale. Per bloccare
  i client bannati prima che Python venga eseguito, usa i
  [firewall edge](edge-firewalls.md), oppure [fail2ban](fail2ban.md) su
  un singolo server raggiunto direttamente.

## Vedi anche {#see-also}

- [PORTING.md](../../../PORTING.md): ogni differenza intenzionale rispetto
  al pacchetto PHP.
- [CHANGELOG.md](../../../CHANGELOG.md).
