# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Język komunikatów agenta: polski (teksty źródłowe) albo angielski (tłumaczenie ze słownika EN).

Skąd język, od najważniejszego:
1. klucz „language” w konfiguracji agenta (/etc/ekranis/agent.json), gdy niepusty: zawsze ten,
2. język serwera z odpowiedzi na rejestrację i raport (pole „language”; starszy serwer go nie podaje),
3. system: EKRANIS_LANG, LC_ALL, LC_MESSAGES, LANG (pierwsza niepusta; „pl…” → polski, inaczej angielski).

Tłumaczy się szablon komunikatu, a wartości wstawia się dopiero potem:
`log.info(_("Rejestruję urządzenie (serial %s) na %s"), serial, server)`, `_("… %s") % wartość`.
Klucze JSON, wartości protokołu i nazwy stanów zostają bez tłumaczenia.
Test agent/tests/test_i18n.py pilnuje, żeby każdy tekst w `_("…")` miał tłumaczenie, a słownik nie miał zbędnych.
"""

import os

LANGUAGES = ("pl", "en")
ENV_VARIABLES = ("EKRANIS_LANG", "LC_ALL", "LC_MESSAGES", "LANG")

_language = None      # None: jeszcze nieustalony, przy pierwszym użyciu z systemu
_from_config = False  # język z konfiguracji ma pierwszeństwo przed językiem serwera

EN = {
    # main.py: wyrejestrowanie (ekranis-uninstall)
    "Urządzenie nie jest zarejestrowane: nie ma czego zgłaszać.": "The device is not enrolled: nothing to report.",
    "Serwer już nie zna tego urządzenia (usunięte albo zablokowane w panelu).":
        "The server no longer knows this device (deleted or blocked in the panel).",
    "Serwer odrzucił wyrejestrowanie: %s": "The server rejected the unregistration: %s",
    "Brak połączenia z serwerem %s: %s": "Cannot connect to the server %s: %s",
    "Wyrejestrowano z %s: ekran zniknął z panelu.": "Unregistered from %s: the screen is gone from the panel.",
    # main.py: pętla agenta
    "Agent %s startuje jako „%s”": "Agent %s starting as \"%s\"",
    "Serwer nie rozpoznaje urządzenia (401).": "The server does not recognize this device (401).",
    "Jest nowy plik enroll; rejestruję urządzenie ponownie.":
        "A new enrollment file is present; enrolling the device again.",
    "Raport odrzucony: %s": "Report rejected: %s",
    "Brak połączenia z serwerem: %s": "No connection to the server: %s",
    "Status urządzenia: %s": "Device status: %s",
    "Nie udało się pobrać manifestu: %s": "Could not download the manifest: %s",
    "Nowy manifest %s; synchronizacja za %.0f s": "New manifest %s; synchronizing in %.0f s",
    "Synchronizacja niepełna (brakujące pliki: %d); ponowię.": "Synchronization incomplete (missing files: %d); will retry.",
    "Manifest %s gotowy (pobrane pliki: %d)": "Manifest %s ready (files downloaded: %d)",
    "Sprzątanie cache: %s": "Cache cleanup: %s",
    "Odtwarzam playlistę (pozycji: %d)": "Playing the playlist (items: %d)",
    "Odtwarzacz: %s": "Player: %s",
    "mpv nie zapisał zrzutu ekranu": "mpv did not save the screenshot",
    "Zrzut ekranu: %s (ponowię za %d s)": "Screenshot: %s (retrying in %d s)",
    "Polecenie z serwera: %s": "Command from the server: %s",
    "restart za chwilę": "restarting shortly",
    "odinstalowuję agenta i wyrejestrowuję ekran": "uninstalling the agent and unregistering the screen",
    "aktualizuję agenta %s z repozytorium serwera": "updating agent %s from the server repository",
    "nieobsługiwane polecenie %r": "unsupported command %r",
    "Nie wysłano wyniku polecenia %s: %s": "Could not send the result of command %s: %s",
    "ścieżka do agent.json": "path to agent.json",
    "jeden cykl: raport, synchronizacja, odtwarzanie": "one cycle: report, synchronization, playback",
    "zgłoś serwerowi wycofanie urządzenia (używa ekranis-uninstall)":
        "report the retirement of the device to the server (used by ekranis-uninstall)",
    "Rejestracja nieudana: %s": "Enrollment failed: %s",
    "Brak tożsamości i pliku enroll (szukam: %s)": "No identity and no enrollment file (looking for: %s)",
    # identity.py
    "Rejestruję urządzenie (serial %s) na %s": "Enrolling the device (serial %s) at %s",
    "Nie mogę usunąć %s; token i tak jest już zużyty.": "Cannot delete %s; the token has been used anyway.",
    "Zarejestrowano jako „%s” (status: %s)": "Enrolled as \"%s\" (status: %s)",
    # display.py
    "Nie udało się włączyć ekranu: %s": "Could not turn the display on: %s",
    "Nie udało się wygasić ekranu: %s": "Could not turn the display off: %s",
    "Ekran %s (%s)": "Display %s (%s)",
    "włączony": "on",
    "wygaszony": "off",
    "ręcznie": "manually",
    "godziny pracy": "working hours",
    # sync.py
    "Nieprawidłowa ścieżka pliku: %r": "Invalid file path: %r",
    "Źródło %s nie dało pliku %s: %s": "Source %s did not provide file %s: %s",
    "nieznany typ źródła %r": "unknown source type %r",
    "niezgodna suma sha256": "sha256 checksum mismatch",
    # player.py
    "Brak gniazd UNIX na tym systemie.": "UNIX sockets are not available on this system.",
    "mpv zamknął połączenie": "mpv closed the connection",
    "mpv nie nasłuchuje na %s": "mpv is not listening on %s",
    "odtwarzacz wyłączony w konfiguracji": "player disabled in the configuration",
}


def normalize(code):
    """„pl”, „pl_PL.UTF-8” → „pl”; „en”, „en-GB” → „en”; inne i puste → None."""
    code = str(code or "").strip().lower()
    for lang in LANGUAGES:
        if code == lang or code.startswith((lang + "_", lang + "-", lang + ".")):
            return lang
    return None


def system_language(environ=None):
    """Język z otoczenia: pierwsza niepusta z EKRANIS_LANG, LC_ALL, LC_MESSAGES, LANG; „pl…” → pl, inaczej en."""
    environ = os.environ if environ is None else environ
    for name in ENV_VARIABLES:
        value = (environ.get(name) or "").strip().lower()
        if value:
            return "pl" if value.startswith("pl") else "en"
    return "en"


def set_language(code):
    """Ustawia język komunikatów (pl/en); nieznany kod nic nie zmienia. Zwraca bieżący język."""
    global _language
    lang = normalize(code)
    if lang:
        _language = lang
    return get_language()


def get_language():
    global _language
    if _language is None:
        _language = system_language()
    return _language


def configure(cfg, environ=None):
    """Język z konfiguracji agenta (klucz „language”), a gdy pusty: z systemu."""
    global _language, _from_config
    lang = normalize(cfg.get("language"))
    _from_config = lang is not None
    _language = lang or system_language(environ)
    return _language


def server_language(code):
    """Język podany przez serwer (rejestracja, raport). Starszy serwer go nie podaje: bez zmian.
    Język ustawiony w konfiguracji agenta ma pierwszeństwo."""
    if code and not _from_config:
        set_language(code)
    return get_language()


def _(text):
    """Tekst w bieżącym języku: po angielsku ze słownika EN, po polsku bez zmian."""
    if get_language() == "en":
        return EN.get(text, text)
    return text
