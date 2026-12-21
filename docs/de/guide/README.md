# Dokumentation zu Shieldon for Python

Die Anleitungen zur Installation, Konfiguration und zum Betrieb von
Shieldon for Python, einer Web Application Firewall für jede
Python-Webanwendung, mit ASGI- und WSGI-Middleware. Beginnen Sie mit
[Installation](installation.md) und [Funktionsweise](how-it-works.md);
alles Weitere können Sie in beliebiger Reihenfolge lesen. Die Startseite
des Projekts ist die [README](../../../README.md).

Dieses Paket ist die Portierung von [Shieldon](https://github.com/terrylinooo/shieldon)
3.x Core, dem PHP-Paket, mit denselben Erkennungsregeln, Standardwerten,
gespeicherten Tabellen und Datenformaten. Die Laravel-Seiten des
PHP-Pakets (das Admin-Panel, die REST-API, der MCP-Server, die
Artisan-Befehle) haben kein Python-Gegenstück: Hier binden Sie die
Firewall im Code ein und ändern sie zur Laufzeit über
[Aktionen](actions.md) und [Laufzeiteinstellungen](configuration.md#run-time-settings).

## Erste Schritte {#getting-started}

| Dokument | Inhalt |
|---|---|
| [Installation](installation.md) | Voraussetzungen, das Paket, die Tabellen, der Aufbau der Firewall, die Client-Adresse hinter einem CDN oder Load Balancer, die geplante Bereinigung, das Aktualisieren von Shieldon. |
| [Funktionsweise](how-it-works.md) | Die Begriffe, die Schutzebenen, die Inspektions-Pipeline, Entscheidungen, Regeln, Filter und Sperren. |
| [Konfiguration](configuration.md) | Die Optionen jeder Stufe, Laufzeiteinstellungen und die Seiten, die Besucher sehen. |
| [Middleware und Frameworks](middleware.md) | Was die ASGI- und WSGI-Middleware antworten, und die Rezepte für Django, Flask, FastAPI, Starlette, Litestar, Quart, Falcon, Pyramid, Bottle, Sanic und aiohttp. |

## Schutz {#protection}

| Dokument | Inhalt |
|---|---|
| [Regelkomponenten](rule-components.md) | Stufen anordnen und umschalten, die Reihenfolgeprüfung, aus Daten aufgebaute Komponenten, eine Anfrage testen. |
| [Honeypot](honeypot.md) | In Ihrem JavaScript versteckte Köder-URLs, die jeden sperren, der eine davon aufruft. |
| [Scanner-Probes](scanner-probes.md) | Die Pfade ablehnen, die Schwachstellen-Scanner testen, und diejenigen sperren, die es weiter versuchen. |
| [Anfragen für andere Websites sperren](cross-site-bans.md) | Warum eine Anfrage, die ein Browser für eine andere Website gestellt hat, standardmäßig nicht gesperrt wird, und der Schalter, der sie sperrt. |
| [Der JavaScript-Cookie](javascript-cookie.md) | Clients herausfordern, die kein JavaScript ausführen, und AJAX- und API-Clients funktionsfähig halten. |
| [CAPTCHA-Treiber](captcha.md) | Bild, Proof of Work, Slider-Puzzle, reCAPTCHA und Turnstile: was jeder nachweist und was er kostet. |

## Betrieb {#operations}

| Dokument | Inhalt |
|---|---|
| [Sperren, Freigaben und die Bereinigung](actions.md) | Adressen aus Ihrem Code sperren und freigeben, und Abgelaufenes entfernen. |
| [Speicher](storage.md) | Die SQL-Stores auf SQLite, MySQL, MariaDB oder PostgreSQL, die Zähler-Stores und die Tabellen. |
| [Benachrichtigungen](alerts.md) | Sperr-Benachrichtigungen über Slack, Discord und Telegram, und der Schutz vor Benachrichtigungsfluten. |
| [Edge-Firewalls](edge-firewalls.md) | Dauerhafte Sperren an Cloudflare, AWS WAF, Google Cloud Armor oder Azure WAF übertragen, und die Client-Adresse hinter einem Edge auslesen. |
| [Blockieren auf dem Server mit fail2ban](fail2ban.md) | Gesperrte Adressen auf einem einzelnen, direkt erreichbaren Server verwerfen. |
| [Betrieb auf mehreren Servern](several-servers.md) | Welcher Zustand wo liegt und was alle Server gemeinsam nutzen müssen. |
| [Bekannte Einschränkungen](known-limitations.md) | Kompromisse, die Sie kennen sollten. |

## Erweiterung {#extending}

| Dokument | Inhalt |
|---|---|
| [Erweiterung](extending.md) | Eigene Stufen, CAPTCHA-Treiber, Stores und Einstellungen. |

## Für Mitwirkende {#for-contributors}

[PORTING.md](../../../PORTING.md) erklärt, wie diese Portierung dem
PHP-Quellcode folgt, und listet jede bewusste Abweichung auf.
[CHANGELOG.md](../../../CHANGELOG.md) listet die Änderungen pro Release auf.
