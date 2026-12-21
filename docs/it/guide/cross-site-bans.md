# Bannare le richieste effettuate per altri siti

[Tutta la documentazione](README.md)

L'[honeypot](honeypot.md) e le [sonde degli scanner](scanner-probes.md)
bannano un client che richiede un URL che nessun visitatore del tuo sito
chiede. Questa pagina spiega perché una richiesta effettuata da un browser
per un altro sito viene negata ma, per impostazione predefinita, non
bannata, che cosa intercetta l'opzione che banna anche queste richieste e
quanto costa.

## Il rischio {#the-risk}

Entrambi gli URL sono pubblici, quindi chiunque può inserirne uno in una
pagina: un `<img src="https://your-site/.env">` su un forum fa sì che il
browser di ogni lettore lo richieda, dall'indirizzo del lettore stesso.
Bannare queste richieste permetterebbe a qualsiasi pagina di far bannare
i tuoi visitatori.

## Cosa inviano i browser {#what-browsers-send}

I browser indicano da dove proviene una richiesta nell'header `Sec-Fetch-Site`:

| Valore | Richiesta |
|---|---|
| `same-origin` | Dalle tue stesse pagine. |
| `none` | Un indirizzo digitato, oppure un segnalibro. |
| `same-site` | Da un'altra origine dello stesso sito (un sottodominio fratello). |
| `cross-site` | Da qualsiasi altro sito. |

Per impostazione predefinita, una richiesta effettuata per un altro sito o
un'altra origine (`cross-site` o `same-site`) viene negata, ma non banna
nessuno. Ogni fase dispone di un'opzione per bannare anche queste
richieste, entrambe disattivate per impostazione predefinita:

```python
from shieldon.honeypot.trap_file import TrapFile
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue

honeypot = HoneypotRule(TrapFile("/srv/myapp/shieldon-honeypot.json"), ban_cross_site=True)
probes = ProbeRule(ProbeCatalogue(DefaultCatalogue.groups()), ban_cross_site=False)
```

Le impostazioni di runtime `honeypot.ban_cross_site` e
`probes.ban_cross_site` contengono le stesse opzioni; consulta
[Configurazione](configuration.md#run-time-settings).

## L'opzione {#the-switch}

- **Disattivata** (predefinita): nessuno può far bannare i tuoi
  visitatori incorporando l'URL. Tuttavia, l'header è ciò che dichiara il
  client, quindi uno scanner che invia `Sec-Fetch-Site: cross-site` a
  ogni richiesta viene negato ogni volta e non viene mai bannato.
- **Attivata**: quegli scanner vengono bannati, e con essi qualsiasi
  visitatore il cui browser sia stato portato da una pagina a richiedere
  l'URL (un'immagine, un link ping, un prefetch, un link seguito), su
  qualsiasi sito, finché quella pagina resta online.

L'opzione intercetta solo uno scanner ingenuo che falsifica `cross-site`.
Uno scanner che invia ciò che invia un indirizzo digitato
(`Sec-Fetch-Site: none` con `Sec-Fetch-Dest: document`) viene negato ogni
volta ma non viene mai bannato, indipendentemente da come sia impostata
l'opzione: una persona che incolla l'URL invia gli stessi header.

## Perché ci sono due opzioni {#why-there-are-two-switches}

Le opzioni sono separate perché lo sono anche i rischi. Un percorso sonda
è noto a tutti, quindi qualsiasi pagina può incorporarne uno. Una
trappola honeypot è nascosta nei tuoi script, e una pagina deve prima
leggere il tuo bundle per trovarne una; attivare l'opzione dell'honeypot
costa meno. Lascia disattivata l'opzione delle sonde, a meno che scanner
del genere non ti diano più fastidio di quel rischio.

Un browser troppo vecchio per inviare `Sec-Fetch-*` (Safari prima del
2023) viene bannato in ogni caso, come uno scanner.

## Vedi anche {#see-also}

- [Honeypot](honeypot.md#hits-that-do-not-ban): gli altri hit che
  l'honeypot nega senza applicare un ban.
- [Sonde degli scanner](scanner-probes.md#hits-that-do-not-ban).
