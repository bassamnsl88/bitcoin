# Redis-Queue-Worker

Dieser einfache Python-Worker liest JSON-Nachrichten aus einer Redis-Liste,
verschiebt sie atomar in eine Verarbeitungsliste und legt eine Bestätigung in
einer Ergebnisliste ab. Ungültiges JSON wird als abgelehnte Nachricht
zurückgegeben. Der Worker führt keine Befehle aus und interpretiert die
Nachrichten nicht als Code.

## Voraussetzungen

- Linux mit `systemd`
- Python 3.12 oder neuer
- Redis 2.8 oder neuer, erreichbar über eine Redis-URL

## Installation

Führe die folgenden Befehle im Verzeichnis `contrib/redis-queue-worker` des
Repositorys aus:

```sh
sudo useradd --system --home /opt/redis-queue-worker --shell /usr/sbin/nologin redis-worker
sudo install -d -o redis-worker -g redis-worker /opt/redis-queue-worker
sudo install -d -o redis-worker -g redis-worker /opt/redis-queue-worker/redis_queue_worker
sudo install -o redis-worker -g redis-worker worker.py requirements.txt /opt/redis-queue-worker/
sudo install -o redis-worker -g redis-worker redis_queue_worker/*.py \
  /opt/redis-queue-worker/redis_queue_worker/
sudo -u redis-worker python3 -m venv /opt/redis-queue-worker/.venv
sudo -u redis-worker /opt/redis-queue-worker/.venv/bin/pip install \
  -r /opt/redis-queue-worker/requirements.txt
sudo install -m 0640 -o root -g redis-worker /dev/null /etc/redis-queue-worker.env
```

In `/etc/redis-queue-worker.env` können folgende Werte gesetzt werden:

```ini
REDIS_URL=redis://127.0.0.1:6379/0
REDIS_INPUT_QUEUE=worker:jobs
REDIS_PROCESSING_QUEUE=worker:processing
REDIS_RESULTS_QUEUE=worker:results
REDIS_PROCESSING_MAX_AGE_SECONDS=300
LOG_LEVEL=INFO
```

Die Datei kann Redis-Zugangsdaten enthalten und muss deshalb für andere
Benutzer unlesbar bleiben. Für Redis über ein nicht vertrauenswürdiges Netzwerk
sollte eine TLS-Redis-URL (`rediss://`) und ein geeignetes
Zugangsdaten-/Zertifikatsmanagement verwendet werden.

Installiere die Unit-Datei und starte den Dienst:

```sh
sudo install -m 0644 redis-queue-worker.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now redis-queue-worker.service
```

## Betrieb

```sh
sudo systemctl status redis-queue-worker.service
sudo journalctl -u redis-queue-worker.service -f
sudo systemctl stop redis-queue-worker.service
sudo systemctl start redis-queue-worker.service
```

`SIGTERM` und `SIGINT` lösen einen kontrollierten Stopp aus. Bei
Redis-Verbindungsfehlern versucht der Worker die Verbindung mit exponentieller
Wartezeit und Full Jitter erneut. Nach fünf fehlgeschlagenen Bestätigungen wird
die Nachricht atomar nach `worker:dead-letter` verschoben. Die Liste behält
höchstens die letzten 1.000 Einträge; bei einem Redis-Ausfall während dieser
Verschiebung bleibt die Nachricht in der Verarbeitungsliste und wird beim
nächsten Start wiederhergestellt.

`redis_queue_worker.health.health_check(redis_client)` liefert `ok`,
`processed_count`, `dead_letter_depth` und `last_error_ts` sowie die lokalen
Statistiken `processed`, `failed`, `dead_lettered`, `retried`,
`last_latency_ms` und `uptime_seconds`. Der Zeitstempel ist die Unix-Zeit des
letzten Redis-Fehlers im aktuellen Prozess. Die lokalen Statistiken werden als
JSON-serialisierbare Momentaufnahme bereitgestellt; der Worker stellt selbst
keinen HTTP-Endpunkt bereit.

Ein Watchdog prüft alle 30 Sekunden die Verarbeitungszeit. Einträge, die älter
als `REDIS_PROCESSING_MAX_AGE_SECONDS` sind (Standard: 300 Sekunden), werden
atomar in die Eingabeliste zurückgestellt. Der Worker speichert dafür
Zeitstempel im Redis-Sorted-Set `worker:processing:started`; diese Redis-Keys
müssen von anderen Queue-Namen getrennt bleiben.

## Nachrichtenformat

Produzenten schreiben JSON als String in die Eingabeliste, zum Beispiel:

```sh
redis-cli LPUSH worker:jobs '{"id":"example-1","value":42}'
```

Ergebnisse werden als JSON in `worker:results` angefügt und können mit
`redis-cli RPOP worker:results` gelesen werden. Gültige JSON-Nachrichten
erhalten den Status `acknowledged`; ungültige Nachrichten erhalten den Status
`rejected`. Die Listen dürfen nicht denselben Namen haben. Für diesen
Beispiel-Worker sollte jeweils nur eine Instanz betrieben werden. Clients auf
verschiedenen Geräten können dieselben Listen verwenden, sofern sie Redis
sicher erreichen können.

## Tests

```sh
python3 -m pip install -r requirements.txt
python3 -m py_compile worker.py test_worker.py redis_queue_worker/*.py
python3 -m unittest -v
```
