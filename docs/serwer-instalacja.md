# Serwer ekranis: instalacja, kopie zapasowe, odtwarzanie

Dla: administratora IT, który stawia serwer na maszynie z Linuksem (Debian/Ubuntu) z Dockerem.

Serwer działa w kontenerach z gotowego obrazu `ghcr.io/cyryllo/ekranis-server` (GitHub Container Registry, amd64
i arm64); na serwerze nic się nie kompiluje ani nie buduje. Budowa obrazu z kodu (dla programistów):
[rozwoj.md](rozwoj.md).

Oznaczenia: `<NAZWA>` to nazwa DNS serwera (np. `ekranis.firma.local`), `<IP>` to jego adres, `<PODSIEĆ_EKRANÓW>` to podsieć Raspberry Pi (np. `192.168.50.0/24`). Polecenia `srv$` wykonujesz na serwerze.

## Szybka instalacja (czysty Debian)

Kroki 1–8 poniżej wykonuje automatycznie `deploy/host/install-dev-host.sh`:
- pakiety systemowe: git, rsync, openssl, NFS, chrony (NTP), automatyczne aktualizacje bezpieczeństwa, htop, jq;
- na hoście, do testów innych aplikacji: Apache2 (HTTPS na certyfikacie z wewnętrznego CA), PHP z typowymi rozszerzeniami i composerem, PostgreSQL (tylko `127.0.0.1:5432`);
- Docker z oficjalnego repozytorium download.docker.com (pakiety Dockera z Debiana usuwa);
- katalogi danych, `.env` z losowymi hasłami, certyfikaty, NFS, kopie zapasowe, pobranie obrazów i start kontenerów.

```
srv$ sudo git clone https://github.com/cyryllo/Ekranis.git /opt/ekranis
srv$ sudo bash /opt/ekranis/deploy/host/install-dev-host.sh --ip <IP>                  # z Apache/PHP na 80/443
srv$ sudo bash /opt/ekranis/deploy/host/install-dev-host.sh --ip <IP> --no-web-stack   # sam Ekranis na 80/443
```

Z Apache porty 80/443 są zajęte, więc Ekranis działa na własnych: **8443** (HTTPS) i **8080** (przekierowanie na 8443). Panel: `https://<IP>:8443/panel/`. Ekrany łączą się pod `EKRANIS_PUBLIC_URL` z pliku rejestracyjnego, a ten adres zawiera już port. Inne porty: opcje `--http-port`/`--https-port`. Liczą się tylko przy pierwszej instalacji; potem obowiązuje `deploy/.env` (`EKRANIS_HTTP_PORT`, `EKRANIS_HTTPS_PORT`, a także port w `EKRANIS_PUBLIC_URL` i `EKRANIS_CSRF_TRUSTED_ORIGINS`).

Baza Ekranis to osobny PostgreSQL w kontenerze, bez wystawionego portu. Systemowy PostgreSQL służy innym aplikacjom; Ekranis go nie używa. Skrypt nie włącza zapory, żeby nie odciąć SSH (zasady w punkcie 7).

Potem jednorazowo konto administratora:

```
srv$ sudo docker compose -f /opt/ekranis/deploy/docker-compose.yml exec app python manage.py createsuperuser
```

Opis poszczególnych kroków, odtwarzanie i aktualizacje: dalej w tym dokumencie.

## 1. Wymagania

- Linux (Debian 12 lub Ubuntu 24.04), 4–8 vCPU, 8 GB RAM.
- Dysk na media: około 2× rozmiar biblioteki, na start 200–500 GB. Na kopie zapasowe najlepiej osobny dysk albo zasób sieciowy.
- Docker Engine z pluginem `compose` (instalacja według docs.docker.com dla danej dystrybucji).
- Dostęp do `ghcr.io` (pobranie obrazu serwera) i Docker Hub (PostgreSQL, Valkey, nginx) przy instalacji
  i aktualizacji; potem serwer działa bez internetu.
- Pakiety: `git`, `rsync`, `openssl`, `nfs-kernel-server`.
- Stały adres IP i wpis DNS `<NAZWA>` → `<IP>`.
- Serwer NTP w sieci (ekrany i serwer muszą mieć ten sam czas).

## 2. Kod i katalogi

```
srv$ sudo git clone https://github.com/cyryllo/Ekranis.git /opt/ekranis
srv$ sudo mkdir -p /srv/ekranis/media /srv/ekranis/incoming /srv/ekranis/exports /srv/ekranis/screenshots /srv/ekranis/thumbs /srv/ekranis-backup
```

Z repozytorium potrzebny jest katalog `deploy/` (Compose, nginx, certyfikaty, skrypty hosta); obraz serwera
przychodzi gotowy. Bez dostępu do GitHuba: na komputerze z kodem `git archive --format=tar.gz -o ekranis.tar.gz HEAD`,
skopiuj plik na serwer i rozpakuj do `/opt/ekranis`.

## 3. Certyfikat HTTPS

Panel i ekrany łączą się z serwerem tylko przez HTTPS. Certyfikat można dostarczyć na dwa sposoby:

- **Reverse proxy (zalecane)**: HTTPS obsługuje proxy, które i tak jest albo łatwo je postawić (Nginx Proxy
  Manager, Apache, nginx, Caddy, Traefik). Certyfikat może być publiczny (Let's Encrypt, odnawiany automatycznie)
  albo z firmowego CA, którym komputery już ufają, więc nie trzeba rozsyłać nowego urzędu. Opis: [3a](#3a-za-reverse-proxy).
- **Wbudowane wewnętrzne CA**: najprostsze, bez dodatkowych usług; nginx Ekranisu sam obsługuje HTTPS na certyfikacie
  z `make-certs.sh`, a CA trzeba dodać do zaufanych na komputerach IT. Tak instaluje `install-dev-host.sh`. Opis: [3b](#3b-wbudowane-ca).

### 3a. Za reverse proxy

Proxy przyjmuje HTTPS i przekazuje ruch do nginx Ekranisu po zwykłym HTTP. Wbudowany nginx zostaje, bo wysyła
ekranom pliki (ze wznawianiem pobierania) i repozytorium APT bez udziału aplikacji.

W `deploy/.env`:

```
COMPOSE_FILE=docker-compose.yml:docker-compose.proxy.yml
EKRANIS_HTTP_PORT=8080                   # port HTTP, na który proxy przekazuje ruch
EKRANIS_HTTP_BIND=127.0.0.1              # proxy na tej samej maszynie; na innej: 0.0.0.0 (i zapora, punkt 7)
EKRANIS_TRUSTED_PROXY=172.16.0.0/12      # skąd przychodzi proxy: sieci Dockera albo adres proxy, np. 10.0.0.5
EKRANIS_BEHIND_PROXY=1
EKRANIS_PUBLIC_URL=https://<NAZWA>       # adres na proxy, bez portu 8080
EKRANIS_CSRF_TRUSTED_ORIGINS=https://<NAZWA>
EKRANIS_ALLOWED_HOSTS=<NAZWA>
EKRANIS_CA_PEM_FILE=                      # puste przy certyfikacie publicznym, firmowe CA: patrz niżej
#EKRANIS_NFS_HOST=<IP>                   # gdy <NAZWA> wskazuje na proxy na innej maszynie
```

Potem `sudo docker compose up -d` (tryb proxy wymaga Docker Compose 2.24 lub nowszego). Wbudowany nginx słucha
wtedy tylko HTTP na `EKRANIS_HTTP_BIND:EKRANIS_HTTP_PORT`; port HTTPS Ekranisu nie jest publikowany.

Ważne:
- **Adres ekranu.** Serwer udostępnia pliki przez NFS na adres IP ekranu, więc musi znać prawdziwy adres, a nie
  adres proxy. Proxy przekazuje go w nagłówku `X-Forwarded-For`, a Ekranis przyjmuje ten nagłówek tylko od
  `EKRANIS_TRUSTED_PROXY`. Proxy na tej samej maszynie (także w Dockerze) łączy się z sieci Dockera, więc wystarczy
  domyślne `172.16.0.0/12`; proxy na innej maszynie: jej adres IP.
- **NFS.** Ekrany montują NFS z hosta, którego nazwa jest w `EKRANIS_PUBLIC_URL`. Gdy ta nazwa wskazuje na proxy
  na innej maszynie, podaj adres serwera Ekranis w `EKRANIS_NFS_HOST`.
- **Zaufanie ekranów.** Certyfikat publiczny (Let's Encrypt): `EKRANIS_CA_PEM_FILE` puste, ekrany ufają mu same.
  Certyfikat z firmowego CA: zapisz certyfikat tego CA (PEM) jako `deploy/certs/ca.crt` i zostaw
  `EKRANIS_CA_PEM_FILE=/srv/ekranis/certs/ca.crt`; trafi do plików rejestracyjnych ekranów.
- **Duże pliki.** Proxy musi przyjąć wgrywanie do 2 GB, nie buforować go w całości i czekać na odpowiedź
  co najmniej 300 s (konwersja prezentacji, długie pobieranie przez ekrany).
- **Ekrany zarejestrowane wcześniej** z certyfikatem wbudowanego CA ufają tylko jemu (agent w wersji 0.9.5 i starszych).
  Przed przełączeniem na proxy zaktualizuj na nich agenta albo zarejestruj je ponownie.

**Nginx Proxy Manager.** Hosts → Proxy Hosts → Add Proxy Host:
1. *Details*: Domain Names `<NAZWA>`, Scheme `http`, Forward Hostname/IP: adres serwera Ekranis, Forward Port `8080`.
   Gdy NPM działa w Dockerze na tej samej maszynie, `127.0.0.1` oznacza jego własny kontener: podaj adres IP
   hosta i ustaw `EKRANIS_HTTP_BIND` na ten adres (albo `0.0.0.0`).
2. *SSL*: Request a new SSL Certificate (Let's Encrypt) albo własny certyfikat; włącz Force SSL i HTTP/2.
3. *Advanced*, Custom Nginx Configuration:
   ```
   client_max_body_size 2g;
   proxy_request_buffering off;
   proxy_read_timeout 300s;
   ```

NPM sam ustawia nagłówki `Host`, `X-Forwarded-For` i `X-Forwarded-Proto`.

Let's Encrypt w sieci wewnętrznej: wyzwanie HTTP wymaga, żeby serwer był widoczny z internetu, więc w zamkniętej
sieci użyj wyzwania DNS (NPM: „Use a DNS Challenge”, obsługuje wielu dostawców DNS) z nazwą w domenie, którą
firma ma u publicznego dostawcy, np. `ekranis.firma.pl` rozwiązywaną wewnętrznie na adres serwera.

**Apache** (moduły: `sudo a2enmod ssl proxy proxy_http headers`):

```apache
<VirtualHost *:443>
    ServerName <NAZWA>
    SSLEngine on
    SSLCertificateFile    /etc/ssl/ekranis/ekranis.crt
    SSLCertificateKeyFile /etc/ssl/ekranis/ekranis.key

    ProxyPreserveHost On
    ProxyPass        / http://127.0.0.1:8080/ timeout=300
    ProxyPassReverse / http://127.0.0.1:8080/
    RequestHeader set X-Forwarded-Proto "https"
    LimitRequestBody 0
</VirtualHost>

<VirtualHost *:80>
    ServerName <NAZWA>
    Redirect permanent / https://<NAZWA>/
</VirtualHost>
```

`X-Forwarded-For` Apache dodaje sam. `LimitRequestBody 0` zdejmuje limit Apache (domyślnie 1 GB); rozmiar
wgrywanych plików ogranicza Ekranis (2 GB).

**nginx**:

```nginx
server {
    listen 443 ssl;
    server_name <NAZWA>;
    ssl_certificate     /etc/ssl/ekranis/ekranis.crt;
    ssl_certificate_key /etc/ssl/ekranis/ekranis.key;

    client_max_body_size 2g;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host $http_host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto https;
        proxy_read_timeout 300s;
        proxy_request_buffering off;
        proxy_buffering off;
    }
}

server {
    listen 80;
    server_name <NAZWA>;
    return 301 https://$host$request_uri;
}
```

**Caddy** (certyfikat Let's Encrypt albo `tls internal` z własnym CA Caddy; nagłówki ustawia sam):

```
<NAZWA> {
    reverse_proxy 127.0.0.1:8080
}
```

Sprawdzenie: `curl -I https://<NAZWA>/panel/logowanie/` zwraca `200`, a w panelu na stronie ekranu (po jego
zgłoszeniu) widać adres IP ekranu, nie proxy.

### 3b. Wbudowane CA

```
srv$ cd /opt/ekranis/deploy
srv$ sudo ./make-certs.sh --dns <NAZWA> --ip <IP>
```

Skrypt tworzy:
- `deploy/ca/`: klucz i certyfikat CA. Nie trafia do żadnego kontenera; jest w kopii zapasowej.
- `deploy/certs/`: `server.crt`, `server.key` (nginx) oraz kopia `ca.crt` (pliki rejestracyjne ekranów).
- `deploy/apt-key/` (tworzy panel przy pierwszym starcie): klucz GPG podpisujący repozytorium APT agenta.
  Jest w kopii zapasowej; bez niego ekrany nie przyjmą aktualizacji (trzeba by im rozesłać nowy klucz).

`deploy/certs/ca.crt` dodaj do zaufanych urzędów na komputerach IT (np. zasadą grupy), żeby przeglądarka nie ostrzegała. Ekrany dostają CA w pliku rejestracyjnym.

Certyfikat serwera jest ważny 825 dni. Odnowienie tym samym CA (ekrany nie wymagają zmian):

```
srv$ sudo ./make-certs.sh --dns <NAZWA> --ip <IP> --renew && sudo docker compose restart nginx
```

## 4. Konfiguracja

```
srv$ sudo cp .env.example .env && sudo chmod 600 .env
srv$ python3 -c "import secrets; print(secrets.token_urlsafe(50))"    # EKRANIS_SECRET_KEY
srv$ python3 -c "import secrets; print(secrets.token_urlsafe(24))"    # hasło bazy
```

W `.env` uzupełnij co najmniej:

| Zmienna | Wartość |
| --- | --- |
| `POSTGRES_PASSWORD` | wygenerowane hasło bazy |
| `EKRANIS_DATABASE_URL` | `postgres://ekranis:<to samo hasło>@db:5432/ekranis` |
| `EKRANIS_SECRET_KEY` | wygenerowany klucz |
| `EKRANIS_ALLOWED_HOSTS` | `<NAZWA>,<IP>` |
| `EKRANIS_CSRF_TRUSTED_ORIGINS` | `https://<NAZWA>` |
| `EKRANIS_PUBLIC_URL` | `https://<NAZWA>` (ten adres trafi do plików rejestracyjnych) |
| `EKRANIS_HTTP_PORT`, `EKRANIS_HTTPS_PORT` | domyślnie 80/443; inne, gdy porty zajmuje np. Apache (wtedy port także w dwóch wierszach powyżej, np. `https://<NAZWA>:8443`) |
| `EKRANIS_CA_PEM_FILE` | `/srv/ekranis/certs/ca.crt` (zostaw z przykładu) |
| `EKRANIS_IMAGE` | puste = najnowsze wydanie (`ghcr.io/cyryllo/ekranis-server:latest`); przypięta wersja, np. `ghcr.io/cyryllo/ekranis-server:0.9.7`, jeśli aktualizacje mają być tylko świadome |

Pliki usuniętych materiałów (oryginał, miniatura, wersje pod profile wyświetlania, źródło prezentacji) worker kasuje
sam: sprawdza co 6 godzin i usuwa pliki, których od co najmniej `EKRANIS_ORPHAN_GRACE_HOURS` godzin (domyślnie 48)
nie używa żaden wpis w bazie. Zapas daje ekranom czas na odświeżenie listy plików. Podgląd bez zmian:
`docker compose exec app python manage.py cleanup_storage --dry-run`.

## 5. Start

```
srv$ cd /opt/ekranis/deploy
srv$ sudo docker compose pull                   # obrazy: serwer Ekranis, PostgreSQL, Valkey, nginx
srv$ sudo docker compose up -d
srv$ sudo docker compose ps                     # wszystkie usługi: running / healthy
srv$ sudo docker compose exec app python manage.py createsuperuser
```

Panel: `https://<NAZWA>/panel/` (z innym portem: `https://<NAZWA>:<PORT>/panel/`). Migracje bazy wykonują się same przy każdym starcie kontenera `app`.

Tagi obrazu: `latest` (najnowsze wydanie), `X.Y.Z` i `X.Y` (konkretna wersja), `edge` (bieżący kod z gałęzi
`main`, przed wydaniem; tylko do testów).

Własne certyfikaty CA, np. gdy serwer SMTP albo proxy ma certyfikat z wewnętrznego urzędu: pliki `*.crt` (PEM)
w `/opt/ekranis/deploy/extra-ca/`, potem `sudo docker compose up -d --force-recreate`. Kontenery dokładają je przy
starcie do zaufanych; `install-dev-host.sh` kopiuje tam CA zaufane przez hosta.

Powiadomienia e-mail: panel → Ustawienia → Powiadomienia e-mail (serwer SMTP, odbiorcy, cisza nocna, „Wyślij test”). Alerty ocenia kontener `beat` co minutę.

Prezentacje (PPTX, PDF) zamienia na filmy lub slajdy kontener `worker` (LibreOffice, poppler, ffmpeg). Obraz ma czcionki zgodne metrycznie z Office (Carlito zamiast Calibri, Caladea zamiast Cambria, Liberation zamiast Arial/Times/Courier). Własne czcionki, np. firmowe, wgraj jako `*.ttf`/`*.otf` do `/opt/ekranis/deploy/extra-fonts/` i uruchom ponownie konwersje: `sudo docker compose up -d --force-recreate worker`. Pliki czcionek nie trafiają do repozytorium.

Import wielu plików naraz z katalogu (pliki trafiają do biblioteki, opcjonalnie do nowej playlisty w kolejności nazw
i do harmonogramu grupy):

```
srv$ sudo docker compose cp ./pliki-recepcja app:/tmp/import
srv$ sudo docker compose exec app python manage.py import_media /tmp/import \
       --folder Recepcja --playlist "Recepcja" --group "Budynek A / Recepcja"
```

## 6. NFS

Serwer zapisuje listę adresów zaakceptowanych ekranów do `/srv/ekranis/exports/ekranis.exports`. Na hoście jednostka systemd sprawdza format pliku i wykonuje `exportfs -ra`.

```
srv$ sudo install -m 755 /opt/ekranis/deploy/host/apply-exports.sh /usr/local/sbin/ekranis-apply-exports
srv$ sudo cp /opt/ekranis/deploy/host/ekranis-exports.path /opt/ekranis/deploy/host/ekranis-exports.service /etc/systemd/system/
srv$ sudo systemctl daemon-reload && sudo systemctl enable --now nfs-server ekranis-exports.path
```

Po zaakceptowaniu pierwszego ekranu sprawdź: `sudo exportfs -v` pokazuje `/srv/ekranis/media` z adresem tego ekranu i opcjami `ro,root_squash`.

## 7. Zapora

| Port | Skąd | Po co |
| --- | --- | --- |
| 443/tcp (8443 na maszynie z Apache) | komputery IT i `<PODSIEĆ_EKRANÓW>` | panel i API ekranów |
| 80/tcp (8080 na maszynie z Apache) | jw. | tylko przekierowanie na HTTPS |
| 2049/tcp | `<PODSIEĆ_EKRANÓW>` | NFS (NFSv4) |
| 22/tcp | komputery IT | SSH |
| 80, 443/tcp | według potrzeb | Apache z innymi aplikacjami (tylko maszyna deweloperska) |

Wszystko inne zablokowane. Porty publikowane przez Dockera omijają reguły `ufw` i łańcuch `INPUT`. Ograniczenia dla portów Ekranis ustaw w łańcuchu `DOCKER-USER` albo na zaporze sieciowej. Reguły zapory ustawia administrator serwera; Ekranis ich nie zmienia.

Przykład dla `DOCKER-USER`: do portów Ekranis tylko komputery IT i ekrany, reszta odrzucona. W tym łańcuchu port docelowy jest już zamieniony na port kontenera, dlatego reguły sprawdzają port, na który łączył się klient (`--ctorigdstport`). `-I` wstawia regułę na początek, więc wyjątki (`RETURN`) dodajemy po regule odrzucającej, żeby stały przed nią:

```
srv# cat > /usr/local/sbin/ekranis-zapora.sh <<'EOF'
#!/bin/sh
# Porty Ekranis (8443 i 8080 na maszynie z Apache) tylko z podanych sieci.
IF=<INTERFEJS>                 # np. eno1 (ip -br addr)
for port in 443 80; do
    iptables -I DOCKER-USER -i "$IF" -p tcp -m conntrack --ctorigdstport "$port" --ctdir ORIGINAL -j DROP
    for net in <PODSIEĆ_IT> <PODSIEĆ_EKRANÓW>; do
        iptables -I DOCKER-USER -i "$IF" -p tcp -m conntrack --ctorigdstport "$port" --ctdir ORIGINAL -s "$net" -j RETURN
    done
done
EOF
srv# chmod 755 /usr/local/sbin/ekranis-zapora.sh && /usr/local/sbin/ekranis-zapora.sh
srv# iptables -L DOCKER-USER -n -v      # kontrola
```

Docker nie rusza łańcucha `DOCKER-USER`, ale reguły znikają po restarcie serwera. Skrypt uruchamiaj przy starcie po Dockerze, np. usługą systemd z `After=docker.service` i `Wants=docker.service` (`Type=oneshot`, `ExecStart=/usr/local/sbin/ekranis-zapora.sh`). Przed ponownym uruchomieniem skryptu bez restartu usuń stare reguły (`iptables -F DOCKER-USER`, jeśli łańcuch nie ma innych reguł). Przy włączonym IPv6 to samo dla `ip6tables`.

## 8. Kopie zapasowe

```
srv$ sudo install -m 755 /opt/ekranis/deploy/host/backup.sh /usr/local/sbin/ekranis-backup
srv$ sudo install -m 755 /opt/ekranis/deploy/host/restore-db.sh /usr/local/sbin/ekranis-restore-db
srv$ sudo cp /opt/ekranis/deploy/host/ekranis-backup.service /opt/ekranis/deploy/host/ekranis-backup.timer /etc/systemd/system/
srv$ sudo systemctl daemon-reload && sudo systemctl enable --now ekranis-backup.timer
srv$ sudo systemctl start ekranis-backup.service && sudo journalctl -u ekranis-backup -n 30   # pierwsza kopia od razu
```

Ustawienia (opcjonalnie) w `/etc/default/ekranis-backup`:

```
BACKUP_DIR=/srv/ekranis-backup        # osobny dysk albo zamontowany zasób
KEEP_DAYS=14
REMOTE_TARGET=                         # kopia poza serwerem, patrz niżej
```

Co jest w kopii:

| Katalog | Zawartość | Jak często |
| --- | --- | --- |
| `db/` | baza (pg_dump), sprawdzana odczytem przed zapisaniem | codziennie, trzymane `KEEP_DAYS` dni |
| `config/` | `.env`, `certs/`, `ca/` (klucz CA), `apt-key/` (podpis repozytorium agenta), `extra-ca/`, `extra-fonts/` | codziennie, trzymane `KEEP_DAYS` dni |
| `media/` | magazyn plików | codziennie, przyrostowo; usunięte z biblioteki zostają w kopii |
| `documents/` | oryginały prezentacji PPTX/PDF (do ponownej konwersji) | codziennie, przyrostowo |

Kopia zawiera hasła i klucz CA, więc katalog kopii ma uprawnienia tylko dla roota. Tak samo zabezpiecz zasób zdalny.

### Kopia poza serwerem (NAS)

Kopia na tym samym dysku nie chroni przed awarią dysku ani serwera. Po każdej kopii `ekranis-backup` wysyła cały katalog kopii na NAS (`rsync`, **bez kasowania** po stronie NAS: utrata kopii lokalnych nie czyści kopii zdalnej; stare kopie na NAS usuwa się po stronie NAS). Nieudana wysyłka to ostrzeżenie w panelu i kod wyjścia 2 usługi; kopia lokalna i tak powstaje.

**Konfiguracja w panelu:** Ustawienia → Kopie zapasowe → „Kopia poza serwerem (NAS)”, potem **Sprawdź połączenie** (zapis i usunięcie pliku próbnego) i **Wyślij teraz**.

| Rodzaj | Pola | Uwagi |
| --- | --- | --- |
| Udział SMB | udział `//nas/udział`, folder, użytkownik, hasło, domena, port (445), wersja SMB | udział montowany tylko na czas kopii (bez wpisu w `/etc/fstab`); wymaga pakietu `cifs-utils` (instaluje go `install-dev-host.sh`); hasło trafia wyłącznie do `/root/.ekranis-nas.cred` (600) |
| rsync przez SSH | serwer, port (22), użytkownik, katalog | serwer generuje klucz `/root/.ssh/ekranis-backup`; panel pokazuje część publiczną do wklejenia na NAS (`~/.ssh/authorized_keys` użytkownika kopii); klucz hosta NAS zapamiętywany przy pierwszym połączeniu |

Ustawienia z panelu trafiają do `/etc/default/ekranis-backup-remote` (zapisuje je `ekranis-backup-control`, który sprawdza każde pole). Ręcznie, bez panelu, można też użyć udziału zamontowanego na stałe: `REMOTE_MODE=path` i `REMOTE_TARGET=/mnt/nas-ekranis`; skrypt sprawdza wtedy, czy udział jest naprawdę zamontowany, i przy odłączonym NAS nie pisze do pustego katalogu na lokalnym dysku.

Test z konsoli: `sudo ekranis-backup --test-remote`, pełna kopia: `sudo systemctl start ekranis-backup.service && sudo journalctl -u ekranis-backup -n 20`.

Testowy NAS (tylko do prób, na tym samym serwerze): `deploy/test-nas/` (kontenery Samba i SSH, porty tylko na `127.0.0.1`: SMB `//127.0.0.1/kopie` port 1445, SSH port 2222, użytkownik `ekranis`; hasło w `deploy/test-nas/.env`).

### Kopie w panelu

Panel → Ustawienia → **Kopie zapasowe** (tylko administratorzy): stan, lista kopii, „Zrób kopię teraz”, przywrócenie bazy (po wpisaniu PRZYWRÓĆ; przed odtworzeniem automatyczna kopia bieżącej bazy) i usunięcie kopii, historia operacji.

Panel nie ma dostępu do kopii. Zapisuje zlecenie do `/srv/ekranis/backup-control/requests/`, a na hoście wykonuje je `ekranis-backup-control` (uruchamiany przez `ekranis-backup-control.path`), który sprawdza zlecenie i woła `ekranis-backup` / `ekranis-restore-db`. Wyniki (`state.json`, `status.json`, `history.json`) nie zawierają sekretów. Diagnostyka:

```
srv$ systemctl status ekranis-backup-control.path
srv$ journalctl -u ekranis-backup-control -n 50
srv$ sudo ekranis-backup-control --refresh      # odświeża listę kopii w panelu
```

Pliki i konfigurację odtwarza się na serwerze (punkt 9); z panelu tylko bazę.

## 9. Odtwarzanie

### Sama baza (np. po błędnej zmianie)

```
srv$ ls /srv/ekranis-backup/db/
srv$ sudo ekranis-restore-db /srv/ekranis-backup/db/ekranis-<DATA>.dump
```

Skrypt prosi o wpisanie `TAK` (w trybie angielskim `YES`), zatrzymuje aplikację, odtwarza bazę i ją uruchamia.

### Cały serwer (nowa maszyna)

1. Wykonaj kroki 1–2 (wymagania, kod, katalogi).
2. Konfiguracja i certyfikaty z kopii:

```
srv$ sudo tar xzf /ścieżka/kopii/config/config-<DATA>.tar.gz -C /opt/ekranis/deploy
```

3. Media i oryginały prezentacji:

```
srv$ sudo rsync -a /ścieżka/kopii/media/ /srv/ekranis/media/
srv$ sudo rsync -a /ścieżka/kopii/documents/ /srv/ekranis/incoming/documents/
```

4. Baza (skrypt sam uruchomi bazę, odtworzy dane i wystartuje resztę):

```
srv$ sudo install -m 755 /opt/ekranis/deploy/host/restore-db.sh /usr/local/sbin/ekranis-restore-db
srv$ cd /opt/ekranis/deploy && sudo docker compose pull
srv$ sudo ekranis-restore-db /ścieżka/kopii/db/ekranis-<DATA>.dump
```

5. Kroki 6–8 (NFS, zapora, kopie zapasowe).
6. Jeśli nowa maszyna ma inny adres IP: popraw DNS albo wystaw certyfikat z nowym IP (`make-certs.sh --renew`). Ekrany łączą się po `EKRANIS_PUBLIC_URL` z ich plików rejestracyjnych, więc nazwa DNS powinna zostać ta sama.

Ekrany nie wymagają zmian: mają swoje klucze, a odtworzona baza je zna. Do czasu odtworzenia grają z lokalnej pamięci.

Raz na kwartał warto zrobić próbne odtworzenie na maszynie testowej.

## 10. Aktualizacja

```
srv$ cd /opt/ekranis && sudo git pull           # nowe pliki w deploy/ (Compose, nginx, skrypty hosta)
srv$ cd deploy && sudo docker compose pull
srv$ sudo docker compose up -d
srv$ sudo docker compose logs --tail 50 app
srv$ sudo docker image prune -f                # stare obrazy
```

Z przypiętą wersją (`EKRANIS_IMAGE=...:X.Y.Z`) najpierw zmień numer w `.env`. Repozytorium warto ustawić na tę
samą wersję (`sudo git checkout vX.Y.Z`), żeby pliki w `deploy/` pasowały do obrazu. Zmiany w kolejnych wersjach:
[CHANGELOG.md](../CHANGELOG.md).

Przed aktualizacją: `sudo systemctl start ekranis-backup.service`.

### Aktualizacja ekranów

Serwer udostępnia ekranom repozytorium APT z agentem w tej samej wersji co serwer
(`https://<serwer>/apt/`, podpisane kluczem z `deploy/apt-key/`; panel odświeża je przy każdym starcie).
Instalacja agenta sama dopisuje to repozytorium, więc po aktualizacji serwera na ekranie wystarczy:

```
pi$ sudo apt update && sudo apt upgrade
```

Ekrany pobierają paczkę tylko z serwera Ekranis (bez internetu). Serwer trzyma trzy ostatnie wersje agenta,
więc w razie problemu można wrócić: `sudo apt install ekranis-agent=<wersja>`.

## 11. Kontrola po instalacji

- [ ] `https://<NAZWA>/panel/` otwiera się bez ostrzeżenia o certyfikacie na komputerze IT
- [ ] logowanie kontem administratora działa
- [ ] plik rejestracyjny z kreatora zawiera `"server": "https://<NAZWA>"` i pole `ca_pem`
- [ ] `https://<NAZWA>/apt/Packages` pokazuje paczkę `ekranis-agent` w wersji serwera, a w `deploy/apt-key/`
      jest klucz podpisu (logi: `docker compose logs app | grep "Repozytorium APT"`)
- [ ] testowy ekran instaluje się skryptem z kreatora (`sudo bash ekranis-install-<nazwa>.sh`)
- [ ] testowy ekran rejestruje się, a po akceptacji `sudo exportfs -v` pokazuje jego adres
- [ ] ekran pobiera pliki przez NFS (szczegóły urządzenia → Synchronizacja → źródło NFS)
- [ ] `systemctl list-timers ekranis-backup.timer` pokazuje następne uruchomienie
- [ ] pierwsza kopia jest w `/srv/ekranis-backup` (db, config, media)
- [ ] próbne odtworzenie bazy przeszło na maszynie testowej
