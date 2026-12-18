# Ekranis server: installation, backups, restore

For: the IT administrator who sets up the server on a Linux machine (Debian/Ubuntu) with Docker.

The server runs in containers from the prebuilt image `ghcr.io/cyryllo/ekranis-server` (GitHub Container Registry, amd64
and arm64); nothing is compiled or built on the server. Building the image from source (for developers):
[development.md](development.md).

Notation: `<NAME>` is the server's DNS name (e.g. `ekranis.company.local`), `<IP>` is its address, `<SCREEN_SUBNET>` is the Raspberry Pi subnet (e.g. `192.168.50.0/24`). Commands marked `srv$` are run on the server.

## Quick installation (clean Debian)

Steps 1-8 below are performed automatically by `deploy/host/install-dev-host.sh`:
- system packages: git, rsync, openssl, NFS, chrony (NTP), automatic security updates, htop, jq;
- on the host, for testing other applications: Apache2 (HTTPS with a certificate from the internal CA), PHP with common extensions and composer, PostgreSQL (only `127.0.0.1:5432`);
- Docker from the official download.docker.com repository (it removes Debian's Docker packages);
- data directories, `.env` with random passwords, certificates, NFS, backups, pulling the images and starting the containers.

```
srv$ sudo git clone https://github.com/cyryllo/Ekranis.git /opt/ekranis
srv$ sudo bash /opt/ekranis/deploy/host/install-dev-host.sh --ip <IP>                  # with Apache/PHP on 80/443
srv$ sudo bash /opt/ekranis/deploy/host/install-dev-host.sh --ip <IP> --no-web-stack   # Ekranis alone on 80/443
```

With Apache, ports 80/443 are taken, so Ekranis runs on its own ports: **8443** (HTTPS) and **8080** (redirect to 8443). Panel: `https://<IP>:8443/panel/`. Screens connect to `EKRANIS_PUBLIC_URL` from the enrollment file, and that address already includes the port. Other ports: the `--http-port`/`--https-port` options. They only matter during the first installation; after that `deploy/.env` applies (`EKRANIS_HTTP_PORT`, `EKRANIS_HTTPS_PORT`, and also the port in `EKRANIS_PUBLIC_URL` and `EKRANIS_CSRF_TRUSTED_ORIGINS`).

The Ekranis database is a separate PostgreSQL in a container, with no exposed port. The system PostgreSQL serves other applications; Ekranis does not use it. The script does not enable the firewall, so as not to cut off SSH (rules in section 7).

Then, once, the administrator account:

```
srv$ sudo docker compose -f /opt/ekranis/deploy/docker-compose.yml exec app python manage.py createsuperuser
```

Description of the individual steps, restore and updates: further in this document.

## 1. Requirements

- Linux (Debian 12 or Ubuntu 24.04), 4-8 vCPU, 8 GB RAM.
- Disk for media: about 2x the library size, 200-500 GB to start with. For backups, ideally a separate disk or a network share.
- Docker Engine with the `compose` plugin (install according to docs.docker.com for your distribution).
- Access to `ghcr.io` (pulling the server image) and Docker Hub (PostgreSQL, Valkey, nginx) during installation
  and updates; after that the server works without internet access.
- Packages: `git`, `rsync`, `openssl`, `nfs-kernel-server`.
- A static IP address and a DNS record `<NAME>` -> `<IP>`.
- An NTP server on the network (screens and server must have the same time).

## 2. Code and directories

```
srv$ sudo git clone https://github.com/cyryllo/Ekranis.git /opt/ekranis
srv$ sudo mkdir -p /srv/ekranis/media /srv/ekranis/incoming /srv/ekranis/exports /srv/ekranis/screenshots /srv/ekranis/thumbs /srv/ekranis-backup
```

From the repository you need the `deploy/` directory (Compose, nginx, certificates, host scripts); the server image
comes prebuilt. Without access to GitHub: on a computer with the code run `git archive --format=tar.gz -o ekranis.tar.gz HEAD`,
copy the file to the server and extract it to `/opt/ekranis`.

## 3. HTTPS certificate

The panel and the screens connect to the server over HTTPS only. The certificate can be provided in two ways:

- **Reverse proxy (recommended)**: HTTPS is handled by a proxy that already exists or is easy to set up (Nginx Proxy
  Manager, Apache, nginx, Caddy, Traefik). The certificate can be public (Let's Encrypt, renewed automatically)
  or from the company CA that computers already trust, so there is no new authority to distribute. Description: [3a](#3a-behind-a-reverse-proxy).
- **Built-in internal CA**: the simplest, with no extra services; the Ekranis nginx handles HTTPS itself with a certificate
  from `make-certs.sh`, and the CA has to be added to the trusted ones on IT computers. This is how `install-dev-host.sh` installs. Description: [3b](#3b-built-in-ca).

### 3a. Behind a reverse proxy

The proxy accepts HTTPS and forwards traffic to the Ekranis nginx over plain HTTP. The built-in nginx stays, because it
sends files to the screens (with resumable downloads) and serves the APT repository without involving the application.

In `deploy/.env`:

```
COMPOSE_FILE=docker-compose.yml:docker-compose.proxy.yml
EKRANIS_HTTP_PORT=8080                   # HTTP port the proxy forwards traffic to
EKRANIS_HTTP_BIND=127.0.0.1              # proxy on the same machine; on another one: 0.0.0.0 (and firewall, section 7)
EKRANIS_TRUSTED_PROXY=172.16.0.0/12      # where the proxy connects from: Docker networks or the proxy address, e.g. 10.0.0.5
EKRANIS_BEHIND_PROXY=1
EKRANIS_PUBLIC_URL=https://<NAME>        # address on the proxy, without port 8080
EKRANIS_CSRF_TRUSTED_ORIGINS=https://<NAME>
EKRANIS_ALLOWED_HOSTS=<NAME>
EKRANIS_CA_PEM_FILE=                      # empty with a public certificate, company CA: see below
#EKRANIS_NFS_HOST=<IP>                   # when <NAME> points to a proxy on another machine
```

Then `sudo docker compose up -d` (proxy mode requires Docker Compose 2.24 or newer). The built-in nginx then listens
only for HTTP on `EKRANIS_HTTP_BIND:EKRANIS_HTTP_PORT`; the Ekranis HTTPS port is not published.

Important:
- **Screen address.** The server shares files over NFS to the screen's IP address, so it has to know the real address, not
  the proxy's address. The proxy passes it in the `X-Forwarded-For` header, and Ekranis accepts this header only from
  `EKRANIS_TRUSTED_PROXY`. A proxy on the same machine (also in Docker) connects from a Docker network, so the default
  `172.16.0.0/12` is enough; a proxy on another machine: its IP address.
- **NFS.** Screens mount NFS from the host whose name is in `EKRANIS_PUBLIC_URL`. When that name points to a proxy
  on another machine, put the Ekranis server address in `EKRANIS_NFS_HOST`.
- **Screen trust.** Public certificate (Let's Encrypt): `EKRANIS_CA_PEM_FILE` empty, screens trust it on their own.
  Certificate from a company CA: save that CA's certificate (PEM) as `deploy/certs/ca.crt` and keep
  `EKRANIS_CA_PEM_FILE=/srv/ekranis/certs/ca.crt`; it will be included in the screens' enrollment files.
- **Large files.** The proxy must accept uploads of up to 2 GB, must not buffer them in full and must wait for a response
  for at least 300 s (presentation conversion, long downloads by screens).
- **Screens enrolled earlier** with the built-in CA certificate trust only that CA (agent version 0.9.5 and older).
  Before switching to the proxy, update the agent on them or enroll them again.

**Nginx Proxy Manager.** Hosts -> Proxy Hosts -> Add Proxy Host:
1. *Details*: Domain Names `<NAME>`, Scheme `http`, Forward Hostname/IP: the Ekranis server address, Forward Port `8080`.
   When NPM runs in Docker on the same machine, `127.0.0.1` means its own container: enter the host's IP address
   and set `EKRANIS_HTTP_BIND` to that address (or `0.0.0.0`).
2. *SSL*: Request a new SSL Certificate (Let's Encrypt) or your own certificate; enable Force SSL and HTTP/2.
3. *Advanced*, Custom Nginx Configuration:
   ```
   client_max_body_size 2g;
   proxy_request_buffering off;
   proxy_read_timeout 300s;
   ```

NPM sets the `Host`, `X-Forwarded-For` and `X-Forwarded-Proto` headers itself.

Let's Encrypt on an internal network: the HTTP challenge requires the server to be reachable from the internet, so on a
closed network use the DNS challenge (NPM: "Use a DNS Challenge", supports many DNS providers) with a name in a domain
the company has at a public provider, e.g. `ekranis.example.com` resolved internally to the server address.

**Apache** (modules: `sudo a2enmod ssl proxy proxy_http headers`):

```apache
<VirtualHost *:443>
    ServerName <NAME>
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
    ServerName <NAME>
    Redirect permanent / https://<NAME>/
</VirtualHost>
```

Apache adds `X-Forwarded-For` itself. `LimitRequestBody 0` removes the Apache limit (1 GB by default); the size of
uploaded files is limited by Ekranis (2 GB).

**nginx**:

```nginx
server {
    listen 443 ssl;
    server_name <NAME>;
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
    server_name <NAME>;
    return 301 https://$host$request_uri;
}
```

**Caddy** (Let's Encrypt certificate or `tls internal` with Caddy's own CA; it sets the headers itself):

```
<NAME> {
    reverse_proxy 127.0.0.1:8080
}
```

Check: `curl -I https://<NAME>/panel/logowanie/` returns `200`, and in the panel the screen's page (after it
reports in) shows the screen's IP address, not the proxy's.

### 3b. Built-in CA

```
srv$ cd /opt/ekranis/deploy
srv$ sudo ./make-certs.sh --dns <NAME> --ip <IP>
```

The script creates:
- `deploy/ca/`: the CA key and certificate. It does not go into any container; it is included in the backup.
- `deploy/certs/`: `server.crt`, `server.key` (nginx) and a copy of `ca.crt` (screen enrollment files).
- `deploy/apt-key/` (created by the panel on first start): the GPG key that signs the agent's APT repository.
  It is included in the backup; without it the screens will not accept updates (you would have to distribute a new key to them).

Add `deploy/certs/ca.crt` to the trusted authorities on IT computers (e.g. via group policy) so that the browser does not show warnings. Screens receive the CA in the enrollment file.

The server certificate is valid for 825 days. Renewal with the same CA (screens need no changes):

```
srv$ sudo ./make-certs.sh --dns <NAME> --ip <IP> --renew && sudo docker compose restart nginx
```

## 4. Configuration

```
srv$ sudo cp .env.example .env && sudo chmod 600 .env
srv$ python3 -c "import secrets; print(secrets.token_urlsafe(50))"    # EKRANIS_SECRET_KEY
srv$ python3 -c "import secrets; print(secrets.token_urlsafe(24))"    # database password
```

In `.env` fill in at least:

| Variable | Value |
| --- | --- |
| `POSTGRES_PASSWORD` | the generated database password |
| `EKRANIS_DATABASE_URL` | `postgres://ekranis:<same password>@db:5432/ekranis` |
| `EKRANIS_SECRET_KEY` | the generated key |
| `EKRANIS_ALLOWED_HOSTS` | `<NAME>,<IP>` |
| `EKRANIS_CSRF_TRUSTED_ORIGINS` | `https://<NAME>` |
| `EKRANIS_PUBLIC_URL` | `https://<NAME>` (this address goes into the enrollment files) |
| `EKRANIS_HTTP_PORT`, `EKRANIS_HTTPS_PORT` | 80/443 by default; different ones when the ports are taken, e.g. by Apache (then also the port in the two rows above, e.g. `https://<NAME>:8443`) |
| `EKRANIS_CA_PEM_FILE` | `/srv/ekranis/certs/ca.crt` (keep the value from the example) |
| `EKRANIS_IMAGE` | empty = latest release (`ghcr.io/cyryllo/ekranis-server:latest`); a pinned version, e.g. `ghcr.io/cyryllo/ekranis-server:0.9.7`, if updates should only be deliberate |

The worker deletes the files of deleted media items by itself (original, thumbnail, versions for display profiles,
presentation source): every 6 hours it removes files that no database entry has used for at least
`EKRANIS_ORPHAN_GRACE_HOURS` hours (48 by default). The grace period gives screens time to refresh their file list.
Preview without changes: `docker compose exec app python manage.py cleanup_storage --dry-run`.

## 5. Start

```
srv$ cd /opt/ekranis/deploy
srv$ sudo docker compose pull                   # images: Ekranis server, PostgreSQL, Valkey, nginx
srv$ sudo docker compose up -d
srv$ sudo docker compose ps                     # all services: running / healthy
srv$ sudo docker compose exec app python manage.py createsuperuser
```

Panel: `https://<NAME>/panel/` (with a different port: `https://<NAME>:<PORT>/panel/`). Database migrations run automatically on every start of the `app` container.

Image tags: `latest` (latest release), `X.Y.Z` and `X.Y` (a specific version), `edge` (current code from the
`main` branch, before release; for testing only).

Your own CA certificates, e.g. when the SMTP server or a proxy has a certificate from an internal authority: `*.crt` files (PEM)
in `/opt/ekranis/deploy/extra-ca/`, then `sudo docker compose up -d --force-recreate`. The containers add them to the
trusted ones at startup; `install-dev-host.sh` copies the CAs trusted by the host there.

Email notifications: panel -> Settings -> Email notifications (SMTP server, recipients, quiet hours, Send test). Alerts are evaluated by the `beat` container every minute.

Presentations (PPTX, PDF) are converted to videos or slides by the `worker` container (LibreOffice, poppler, ffmpeg). The image contains fonts metrically compatible with Office (Carlito instead of Calibri, Caladea instead of Cambria, Liberation instead of Arial/Times/Courier). Upload your own fonts, e.g. corporate ones, as `*.ttf`/`*.otf` to `/opt/ekranis/deploy/extra-fonts/` and restart the conversions: `sudo docker compose up -d --force-recreate worker`. Font files are not added to the repository.

Importing many files at once from a directory (the files go to the library, optionally to a new playlist in name
order and to a group's schedule):

```
srv$ sudo docker compose cp ./files-reception app:/tmp/import
srv$ sudo docker compose exec app python manage.py import_media /tmp/import \
       --folder Reception --playlist "Reception" --group "Building A / Reception"
```

## 6. NFS

The server writes the list of addresses of accepted screens to `/srv/ekranis/exports/ekranis.exports`. On the host, a systemd unit checks the file format and runs `exportfs -ra`.

```
srv$ sudo install -m 755 /opt/ekranis/deploy/host/apply-exports.sh /usr/local/sbin/ekranis-apply-exports
srv$ sudo cp /opt/ekranis/deploy/host/ekranis-exports.path /opt/ekranis/deploy/host/ekranis-exports.service /etc/systemd/system/
srv$ sudo systemctl daemon-reload && sudo systemctl enable --now nfs-server ekranis-exports.path
```

After accepting the first screen, check: `sudo exportfs -v` shows `/srv/ekranis/media` with that screen's address and the options `ro,root_squash`.

## 7. Firewall

| Port | From | Purpose |
| --- | --- | --- |
| 443/tcp (8443 on a machine with Apache) | IT computers and `<SCREEN_SUBNET>` | panel and screen API |
| 80/tcp (8080 on a machine with Apache) | as above | redirect to HTTPS only |
| 2049/tcp | `<SCREEN_SUBNET>` | NFS (NFSv4) |
| 22/tcp | IT computers | SSH |
| 80, 443/tcp | as needed | Apache with other applications (development machine only) |

Everything else blocked. Ports published by Docker bypass `ufw` rules and the `INPUT` chain. Set restrictions for the Ekranis ports in the `DOCKER-USER` chain or on the network firewall. Firewall rules are set by the server administrator; Ekranis does not change them.

Example for `DOCKER-USER`: only IT computers and screens may reach the Ekranis ports, everything else is dropped. In this chain the destination port has already been rewritten to the container port, so the rules match the port the client connected to (`--ctorigdstport`). `-I` inserts a rule at the top, so the exceptions (`RETURN`) are added after the dropping rule to end up before it:

```
srv# cat > /usr/local/sbin/ekranis-firewall.sh <<'EOF'
#!/bin/sh
# Ekranis ports (8443 and 8080 on a machine with Apache) only from the given networks.
IF=<INTERFACE>                 # e.g. eno1 (ip -br addr)
for port in 443 80; do
    iptables -I DOCKER-USER -i "$IF" -p tcp -m conntrack --ctorigdstport "$port" --ctdir ORIGINAL -j DROP
    for net in <IT_SUBNET> <SCREEN_SUBNET>; do
        iptables -I DOCKER-USER -i "$IF" -p tcp -m conntrack --ctorigdstport "$port" --ctdir ORIGINAL -s "$net" -j RETURN
    done
done
EOF
srv# chmod 755 /usr/local/sbin/ekranis-firewall.sh && /usr/local/sbin/ekranis-firewall.sh
srv# iptables -L DOCKER-USER -n -v      # check
```

Docker does not touch the `DOCKER-USER` chain, but the rules are lost when the server restarts. Run the script at boot after Docker, e.g. with a systemd service with `After=docker.service` and `Wants=docker.service` (`Type=oneshot`, `ExecStart=/usr/local/sbin/ekranis-firewall.sh`). Before running the script again without a restart, remove the old rules (`iptables -F DOCKER-USER`, if the chain has no other rules). With IPv6 enabled, do the same with `ip6tables`.

## 8. Backups

```
srv$ sudo install -m 755 /opt/ekranis/deploy/host/backup.sh /usr/local/sbin/ekranis-backup
srv$ sudo install -m 755 /opt/ekranis/deploy/host/restore-db.sh /usr/local/sbin/ekranis-restore-db
srv$ sudo cp /opt/ekranis/deploy/host/ekranis-backup.service /opt/ekranis/deploy/host/ekranis-backup.timer /etc/systemd/system/
srv$ sudo systemctl daemon-reload && sudo systemctl enable --now ekranis-backup.timer
srv$ sudo systemctl start ekranis-backup.service && sudo journalctl -u ekranis-backup -n 30   # first backup right away
```

Settings (optional) in `/etc/default/ekranis-backup`:

```
BACKUP_DIR=/srv/ekranis-backup        # separate disk or a mounted share
KEEP_DAYS=14
REMOTE_TARGET=                         # off-server backup, see below
```

What the backup contains:

| Directory | Contents | How often |
| --- | --- | --- |
| `db/` | database (pg_dump), verified by reading it back before saving | daily, kept for `KEEP_DAYS` days |
| `config/` | `.env`, `certs/`, `ca/` (CA key), `apt-key/` (agent repository signing), `extra-ca/`, `extra-fonts/` | daily, kept for `KEEP_DAYS` days |
| `media/` | file store | daily, incremental; files deleted from the library stay in the backup |
| `documents/` | original PPTX/PDF presentations (for re-conversion) | daily, incremental |

The backup contains passwords and the CA key, so the backup directory is accessible to root only. Secure the remote share the same way.

### Off-server backup (NAS)

A backup on the same disk does not protect against a disk or server failure. After each backup, `ekranis-backup` sends the whole backup directory to the NAS (`rsync`, **without deleting** on the NAS side: losing the local backups does not wipe the remote copy; old backups on the NAS are removed on the NAS side). A failed upload results in a warning in the panel and exit code 2 of the service; the local backup is created anyway.

**Configuration in the panel:** Settings -> Backups -> Off-server backup (NAS), then **Test connection** (writes and deletes a test file) and **Upload now (new backup)**.

| Type | Fields | Notes |
| --- | --- | --- |
| SMB share | share `//nas/share`, folder, user, password, domain, port (445), SMB version | the share is mounted only for the duration of the backup (no entry in `/etc/fstab`); requires the `cifs-utils` package (installed by `install-dev-host.sh`); the password goes only to `/root/.ekranis-nas.cred` (600) |
| rsync over SSH | server, port (22), user, directory | the server generates the key `/root/.ssh/ekranis-backup`; the panel shows the public part to paste on the NAS (`~/.ssh/authorized_keys` of the backup user); the NAS host key is remembered on the first connection |

Settings from the panel are saved to `/etc/default/ekranis-backup-remote` (written by `ekranis-backup-control`, which validates every field). Manually, without the panel, you can also use a permanently mounted share: `REMOTE_MODE=path` and `REMOTE_TARGET=/mnt/nas-ekranis`; the script then checks whether the share is really mounted and, with the NAS disconnected, does not write to an empty directory on the local disk.

Test from the console: `sudo ekranis-backup --test-remote`, full backup: `sudo systemctl start ekranis-backup.service && sudo journalctl -u ekranis-backup -n 20`.

Test NAS (for trials only, on the same server): `deploy/test-nas/` (Samba and SSH containers, ports only on `127.0.0.1`: SMB `//127.0.0.1/kopie` port 1445, SSH port 2222, user `ekranis`; password in `deploy/test-nas/.env`).

### Backups in the panel

Panel -> Settings -> **Backups** (administrators only): status, list of backups, Back up now, database restore (after typing RESTORE; an automatic backup of the current database is made before restoring) and deleting backups, Operation history.

The panel has no access to the backups. It writes a request to `/srv/ekranis/backup-control/requests/`, and on the host the request is carried out by `ekranis-backup-control` (started by `ekranis-backup-control.path`), which validates the request and calls `ekranis-backup` / `ekranis-restore-db`. The results (`state.json`, `status.json`, `history.json`) contain no secrets. Diagnostics:

```
srv$ systemctl status ekranis-backup-control.path
srv$ journalctl -u ekranis-backup-control -n 50
srv$ sudo ekranis-backup-control --refresh      # refreshes the backup list in the panel
```

Files and configuration are restored on the server (section 9); from the panel, only the database.

## 9. Restore

### Database only (e.g. after a wrong change)

```
srv$ ls /srv/ekranis-backup/db/
srv$ sudo ekranis-restore-db /srv/ekranis-backup/db/ekranis-<DATE>.dump
```

The script asks you to type `YES` (`TAK` in Polish mode), stops the application, restores the database and starts it again.

### Whole server (new machine)

1. Perform steps 1-2 (requirements, code, directories).
2. Configuration and certificates from the backup:

```
srv$ sudo tar xzf /path/to/backup/config/config-<DATE>.tar.gz -C /opt/ekranis/deploy
```

3. Media and original presentations:

```
srv$ sudo rsync -a /path/to/backup/media/ /srv/ekranis/media/
srv$ sudo rsync -a /path/to/backup/documents/ /srv/ekranis/incoming/documents/
```

4. Database (the script starts the database itself, restores the data and starts the rest):

```
srv$ sudo install -m 755 /opt/ekranis/deploy/host/restore-db.sh /usr/local/sbin/ekranis-restore-db
srv$ cd /opt/ekranis/deploy && sudo docker compose pull
srv$ sudo ekranis-restore-db /path/to/backup/db/ekranis-<DATE>.dump
```

5. Steps 6-8 (NFS, firewall, backups).
6. If the new machine has a different IP address: update DNS or issue a certificate with the new IP (`make-certs.sh --renew`). Screens connect via `EKRANIS_PUBLIC_URL` from their enrollment files, so the DNS name should stay the same.

Screens need no changes: they have their own keys, and the restored database knows them. Until the restore is done they play from local storage.

It is worth doing a trial restore on a test machine once a quarter.

## 10. Update

```
srv$ cd /opt/ekranis && sudo git pull           # new files in deploy/ (Compose, nginx, host scripts)
srv$ cd deploy && sudo docker compose pull
srv$ sudo docker compose up -d
srv$ sudo docker compose logs --tail 50 app
srv$ sudo docker image prune -f                # old images
```

With a pinned version (`EKRANIS_IMAGE=...:X.Y.Z`), change the number in `.env` first. It is worth setting the repository to the
same version (`sudo git checkout vX.Y.Z`) so that the files in `deploy/` match the image. Changes in successive versions:
[CHANGELOG.md](../../CHANGELOG.md).

Before updating: `sudo systemctl start ekranis-backup.service`.

### Updating screens

The server provides the screens with an APT repository containing the agent in the same version as the server
(`https://<server>/apt/`, signed with the key from `deploy/apt-key/`; the panel refreshes it on every start).
The agent installation adds this repository by itself, so after updating the server it is enough to run on the screen:

```
pi$ sudo apt update && sudo apt upgrade
```

Screens download the package only from the Ekranis server (no internet). The server keeps the last three agent versions,
so if there is a problem you can go back: `sudo apt install ekranis-agent=<version>`.

## 11. Post-installation check

- [ ] `https://<NAME>/panel/` opens without a certificate warning on an IT computer
- [ ] logging in with the administrator account works
- [ ] the enrollment file from the Add device wizard contains `"server": "https://<NAME>"` and the `ca_pem` field
- [ ] `https://<NAME>/apt/Packages` lists the `ekranis-agent` package in the server version, and `deploy/apt-key/`
      contains the signing key (logs: `docker compose logs app | grep "Repozytorium APT"`)
- [ ] a test screen installs with the script from the wizard (`sudo bash ekranis-install-<name>.sh`)
- [ ] a test screen enrolls, and after acceptance `sudo exportfs -v` shows its address
- [ ] the screen downloads files over NFS (device details -> Sync -> NFS source)
- [ ] `systemctl list-timers ekranis-backup.timer` shows the next run
- [ ] the first backup is in `/srv/ekranis-backup` (db, config, media)
- [ ] a trial database restore succeeded on a test machine
