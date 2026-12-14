#!/bin/sh
# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
# Włączanie i wygaszanie obrazu ekranu Ekranis (uruchamia agent przez sudo, bez hasła).
#
#   display-power.sh off   zatrzymuje odtwarzacz i usypia wyjście obrazu
#   display-power.sh on    budzi wyjście obrazu i uruchamia odtwarzacz
#
# Sposób (zmienna EKRANIS_DISPLAY_METHOD w /etc/default/ekranis-agent): auto (domyślnie), cec, fb.
#   cec: telewizor przez HDMI-CEC (cec-ctl z pakietu v4l-utils): standby / włącz, przez każde złącze
#        z CEC (/dev/cec*; Pi 5 ma osobne dla HDMI0 i HDMI1),
#   fb:  usypia wyjście obrazu (DPMS) przez /sys/class/graphics/fb*/blank (monitor „brak sygnału”).
#   auto: CEC, gdy jest dostępne, a wyjście obrazu usypiane zawsze.
set -eu
# Komunikaty po polsku albo po angielsku: EKRANIS_LANG (pl/en), a gdy pusta: LC_ALL, LC_MESSAGES, LANG (pl* → polski).
case "${EKRANIS_LANG:-${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}}" in pl*) EKRANIS_LANG=pl ;; *) EKRANIS_LANG=en ;; esac
export EKRANIS_LANG
msg() { if [ "$EKRANIS_LANG" = pl ]; then printf '%s\n' "$1"; else printf '%s\n' "$2"; fi; }
ACTION="${1:-}"
METHOD=auto
PLAYER=ekranis-player
[ -f /etc/default/ekranis-agent ] && . /etc/default/ekranis-agent
METHOD="${EKRANIS_DISPLAY_METHOD:-$METHOD}"

cec_ok() { command -v cec-ctl >/dev/null 2>&1 && ls /dev/cec* >/dev/null 2>&1; }
use_cec() { [ "$METHOD" = cec ] || { [ "$METHOD" = auto ] && cec_ok; }; }
use_fb() { [ "$METHOD" = fb ] || [ "$METHOD" = auto ]; }
fb_blank() { for f in /sys/class/graphics/fb*/blank; do [ -w "$f" ] && echo "$1" > "$f" || true; done; }
# Polecenie do telewizora (adres 0) przez każde złącze: odpowie to, do którego TV jest podłączony.
cec_send() {
    sent=no
    for dev in /dev/cec*; do
        [ -e "$dev" ] || continue
        cec-ctl -d "$dev" --playback --to 0 "$1" >/dev/null 2>&1 && sent=yes
    done
    [ "$sent" = yes ] || msg "CEC: brak odpowiedzi TV" "CEC: no response from the TV" >&2
}

case "$ACTION" in
    off)
        systemctl stop "$PLAYER" || true
        if use_cec; then cec_send --standby; fi
        if use_fb; then fb_blank 4; fi
        ;;
    on)
        if use_fb; then fb_blank 0; fi
        if use_cec; then cec_send --image-view-on; fi
        systemctl start "$PLAYER"
        ;;
    *)
        msg "Użycie: $0 on|off" "Usage: $0 on|off" >&2
        exit 64
        ;;
esac
