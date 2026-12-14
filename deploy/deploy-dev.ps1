# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
<#
.SYNOPSIS
  Wysyła kod Ekranis na maszynę deweloperską i uruchamia na niej instalację.

.DESCRIPTION
  Dane połączenia czyta z deploy\dev-host.env (plik lokalny, poza repozytorium).
  Kod pochodzi z ostatniego commita (git archive HEAD), więc najpierw zacommituj zmiany.
  Hasła nie są przechowywane w skrypcie: ssh i sudo zapytają o nie same.
  Na serwerze instaluje też Apache2 + PHP i PostgreSQL (do innych aplikacji), więc Ekranis
  działa na własnych portach: 8443 (HTTPS) i 8080. Inne porty: DEV_HTTPS_PORT / DEV_HTTP_PORT
  w dev-host.env (liczą się tylko przy pierwszej instalacji; później obowiązuje deploy/.env na serwerze).

.EXAMPLE
  PS> .\deploy\deploy-dev.ps1                 # wysyłka + instalacja/aktualizacja
  PS> .\deploy\deploy-dev.ps1 -NoWebStack     # bez Apache/PHP/PostgreSQL na hoście, Ekranis na 80/443
  PS> .\deploy\deploy-dev.ps1 -CodeOnly       # tylko wysyłka kodu i przebudowa obrazu z kodu
#>
param(
    [switch]$NoWebStack,
    [switch]$CodeOnly
)
$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $PSScriptRoot "dev-host.env"
if (-not (Test-Path $envFile)) { throw "Brak pliku $envFile" }

# KEY=wartość, komentarze od # (także na końcu linii)
$cfg = @{}
foreach ($line in Get-Content $envFile -Encoding UTF8) {
    $clean = ($line -replace '\s+#.*$', '').Trim()
    if ($clean -eq '' -or $clean.StartsWith('#')) { continue }
    $parts = $clean.Split('=', 2)
    if ($parts.Count -eq 2) { $cfg[$parts[0].Trim()] = $parts[1].Trim() }
}
foreach ($required in 'DEV_HOST', 'DEV_USER') {
    if (-not $cfg[$required]) { throw "Uzupełnij $required w $envFile" }
}
$hostAddr = $cfg['DEV_HOST']
$target = "$($cfg['DEV_USER'])@$hostAddr"
$port = if ($cfg['DEV_SSH_PORT']) { $cfg['DEV_SSH_PORT'] } else { '22' }
$deployRoot = if ($cfg['DEV_DEPLOY_DIR']) { $cfg['DEV_DEPLOY_DIR'] } else { '/opt/ekranis' }
$sshArgs = @('-p', $port)
$scpArgs = @('-P', $port)
if ($cfg['DEV_SSH_KEY']) { $sshArgs += @('-i', $cfg['DEV_SSH_KEY']); $scpArgs += @('-i', $cfg['DEV_SSH_KEY']) }

Write-Host "== Paczka kodu z ostatniego commita"
Push-Location $repo
try {
    $dirty = git status --porcelain
    if ($dirty) { Write-Warning "Są niezacommitowane zmiany; nie trafią na serwer." }
    $archive = Join-Path $env:TEMP "ekranis-src.tar.gz"
    git archive --format=tar.gz -o $archive HEAD
} finally { Pop-Location }

Write-Host "== Wysyłka na $target"
scp @scpArgs $archive "${target}:ekranis-src.tar.gz"
if ($LASTEXITCODE -ne 0) { throw "scp nie powiódł się" }

# Wdrożenie lokalnego kodu: obraz serwera budowany z kodu, nie pobierany z ghcr.io.
$installArgs = "--ip $hostAddr --build-from-source"
if ($cfg['DEV_DNS_NAME']) { $installArgs += " --dns $($cfg['DEV_DNS_NAME'])" }
if ($cfg['DEV_PROXY']) { $installArgs += " --proxy $($cfg['DEV_PROXY'])" }
if ($cfg['DEV_HTTP_PORT']) { $installArgs += " --http-port $($cfg['DEV_HTTP_PORT'])" }
if ($cfg['DEV_HTTPS_PORT']) { $installArgs += " --https-port $($cfg['DEV_HTTPS_PORT'])" }
if ($NoWebStack) { $installArgs += " --no-web-stack" }

# sync-code.sh: pliki usunięte w repozytorium znikają też z serwera, a sekrety i certyfikaty zostają.
$remote = "set -e; T=`$(mktemp -d); tar xzf ~/ekranis-src.tar.gz -C `$T; sudo bash `$T/deploy/host/sync-code.sh ~/ekranis-src.tar.gz $deployRoot; rm -r `$T; rm -f ~/ekranis-src.tar.gz; "
if ($CodeOnly) {
    # Obraz z kodu: COMPOSE_FILE z docker-compose.build.yml w .env (dopisywany, jeśli go brak).
    $remote += "cd $deployRoot/deploy && (sudo grep -q '^COMPOSE_FILE=' .env || echo 'COMPOSE_FILE=docker-compose.yml:docker-compose.build.yml' | sudo tee -a .env >/dev/null) && sudo docker compose up -d --build && sudo docker compose ps"
} else {
    $remote += "sudo bash $deployRoot/deploy/host/install-dev-host.sh --deploy-root $deployRoot $installArgs"
}
Write-Host "== Instalacja na serwerze (ssh/sudo mogą zapytać o hasło)"
ssh -t @sshArgs $target $remote
if ($LASTEXITCODE -ne 0) { throw "Instalacja zakończyła się błędem (kod $LASTEXITCODE)" }
$httpsPort = if ($cfg['DEV_HTTPS_PORT']) { $cfg['DEV_HTTPS_PORT'] } elseif ($NoWebStack) { '443' } else { '8443' }
$portPart = if ($httpsPort -eq '443') { '' } else { ":$httpsPort" }
$name = if ($cfg['DEV_DNS_NAME']) { $cfg['DEV_DNS_NAME'] } else { $hostAddr }
Write-Host "== Gotowe: https://$name$portPart/panel/  (dokładny adres wypisał skrypt na serwerze powyżej)"
