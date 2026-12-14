# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group as AuthGroup
from django.db import transaction
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from devices.models import Device, Group
from library.models import DisplayProfile, Media, Rendition
from library.tasks import prepare_profile
from notifications.mail import MailNotConfigured, send_test_mail
from notifications.models import MailSettings

from .. import backups
from ..access import ADMIN_GROUP, OPERATOR_GROUP, is_admin, panel_view, role_name
from ..audit import audit, changes
from ..forms import DisplayProfileForm, MailSettingsForm, RemoteBackupForm, ScopeForm, TestMailForm, UserCreateForm
from ..models import UserScope
from ..scope import scope_description, set_scope

SECTIONS = [("poczta", "Powiadomienia e-mail"), ("bezpieczenstwo", "Bezpieczeństwo"),
            ("pliki", "Dystrybucja plików"), ("uzytkownicy", "Użytkownicy i role"),
            ("profile", "Profile wyświetlania"), ("kopie", "Kopie zapasowe")]
RESTORE_WORD = "PRZYWRÓĆ"


@panel_view(admin=True)
def settings_page(request):
    section = request.GET.get("sekcja", "poczta")
    if section not in dict(SECTIONS):
        section = "poczta"
    context = {"sections": SECTIONS, "current": section, "cfg": settings}
    if section == "poczta":
        mail = MailSettings.load()
        context["mail"] = mail
        context["mail_form"] = MailSettingsForm(instance=mail)
        context["test_form"] = TestMailForm(initial={"address": request.user.email})
    if section == "pliki":
        context["export_count"] = Device.objects.filter(status=Device.Status.ACTIVE).exclude(last_ip=None).count()
    if section == "uzytkownicy":
        users = get_user_model().objects.order_by("username").prefetch_related("groups")
        scopes = {s.user_id: s for s in UserScope.objects.prefetch_related("groups")}
        all_groups = list(Group.objects.select_related("parent"))
        rows = []
        for u in users:
            scope = scopes.get(u.pk)
            groups = list(scope.groups.all()) if scope else []
            rows.append({
                "u": u, "role": role_name(u), "scope": scope, "scope_groups": groups,
                "scope_form": ScopeForm(prefix=f"u{u.pk}", groups=all_groups,
                                        initial={"limit": bool(scope), "scope_groups": groups}),
            })
        context["users"] = rows
        context["user_form"] = UserCreateForm(groups=all_groups)
    if section == "profile":
        context["profiles"] = profile_rows()
        context["profile_form"] = DisplayProfileForm()
    if section == "kopie":
        context["bk"] = backups.overview()
        context["restore_word"] = RESTORE_WORD
        context["remote_form"] = remote_form(context["bk"])
    return render(request, "panel/settings.html", context)


def remote_form(bk, data=None):
    cfg = bk.get("remote_cfg") or {}
    initial = {k: v for k, v in cfg.items() if k in RemoteBackupForm.base_fields and v not in ("", None)}
    initial["mode"] = cfg.get("mode") if cfg.get("mode") in ("off", "smb", "ssh") else "off"
    return RemoteBackupForm(data, initial=initial, has_password=bool(cfg.get("has_password")))


@panel_view(admin=True)
@require_POST
def backup_remote_save(request):
    bk = backups.overview()
    form = remote_form(bk, request.POST)
    if not form.is_valid():
        for field, errors in form.errors.items():
            label = form.fields[field].label if field in form.fields else ""
            messages.error(request, f"{label}: {' '.join(errors)}" if label else " ".join(errors))
        return _backups_redirect()
    payload = form.payload()
    try:
        backups.submit("configure_remote", request.user.get_username(), remote=payload)
    except backups.BackupError as exc:
        messages.error(request, str(exc))
    else:
        details = {"off": "wyłączona", "smb": payload["smb_share"], "ssh": f"{payload['ssh_user']}@{payload['ssh_host']}"}
        audit(request, "zmiana kopii poza serwerem", "settings", object_repr="Kopie zapasowe",
              details=details[payload["mode"]])  # bez hasła
        messages.success(request, "Zapisano ustawienia NAS. Sprawdź połączenie przyciskiem obok.")
    return _backups_redirect()


@panel_view(admin=True)
@require_POST
def backup_remote_test(request):
    try:
        backups.submit("test_remote", request.user.get_username())
    except backups.BackupError as exc:
        messages.error(request, str(exc))
    else:
        messages.info(request, "Sprawdzam połączenie z NAS. Wynik pojawi się poniżej.")
    return _backups_redirect()


def _backups_redirect():
    return redirect(f"{reverse('panel:settings')}?sekcja=kopie")


@panel_view(admin=True)
def backup_status(request):
    """Fragment strony odświeżany co kilka sekund, gdy trwa operacja."""
    bk = backups.overview()
    return render(request, "panel/_backup_status.html",
                  {"bk": bk, "restore_word": RESTORE_WORD, "remote_form": remote_form(bk)})


@panel_view(admin=True)
@require_POST
def backup_create(request):
    try:
        backups.submit("backup", request.user.get_username())
    except backups.BackupError as exc:
        messages.error(request, str(exc))
    else:
        audit(request, "zlecenie kopii zapasowej", "settings", object_repr="Kopie zapasowe")
        messages.success(request, "Zlecono kopię zapasową. Postęp widać poniżej.")
    return _backups_redirect()


@panel_view(admin=True)
@require_POST
def backup_restore(request):
    name = request.POST.get("file", "")
    if request.POST.get("confirm", "").strip().upper() != RESTORE_WORD:
        messages.error(request, f"Aby przywrócić kopię, wpisz słowo {RESTORE_WORD}.")
        return _backups_redirect()
    try:
        backups.submit("restore", request.user.get_username(), name)
    except backups.BackupError as exc:
        messages.error(request, str(exc))
    else:
        # Wpis przepadnie razem z obecną bazą; trwały ślad jest w historii operacji kopii (poza bazą).
        audit(request, "zlecenie przywrócenia kopii", "settings", object_repr="Kopie zapasowe", details=name)
        messages.warning(request, f"Zlecono przywrócenie {name}. Najpierw powstanie kopia bieżącej bazy. "
                                  "Panel będzie niedostępny przez ok. pół minuty, potem zaloguj się ponownie.")
    return _backups_redirect()


@panel_view(admin=True)
@require_POST
def backup_delete(request):
    name = request.POST.get("file", "")
    try:
        backups.submit("delete", request.user.get_username(), name)
    except backups.BackupError as exc:
        messages.error(request, str(exc))
    else:
        audit(request, "zlecenie usunięcia kopii", "settings", object_repr="Kopie zapasowe", details=name)
        messages.success(request, f"Zlecono usunięcie {name}.")
    return _backups_redirect()


@panel_view(admin=True)
@require_POST
def mail_save(request):
    form = MailSettingsForm(request.POST, instance=MailSettings.load())
    if form.is_valid():
        form.save()
        audit(request, "zmiana ustawień poczty", "settings", object_repr="Powiadomienia e-mail", details=changes(form))
        messages.success(request, "Zapisano ustawienia poczty.")
    else:
        messages.error(request, "; ".join(e for errs in form.errors.values() for e in errs))
    return redirect(f"{reverse('panel:settings')}?sekcja=poczta")


@panel_view(admin=True)
@require_POST
def mail_test(request):
    form = TestMailForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Podaj poprawny adres testowy.")
    else:
        try:
            send_test_mail(form.cleaned_data["address"])
        except MailNotConfigured as exc:
            messages.error(request, str(exc))
        except Exception as exc:  # noqa: BLE001 - komunikat z serwera SMTP pokazujemy administratorowi
            messages.error(request, f"Wysyłka nie powiodła się: {exc}")
        else:
            messages.success(request, f"Wysłano testową wiadomość na {form.cleaned_data['address']}.")
    return redirect(f"{reverse('panel:settings')}?sekcja=poczta")


@panel_view(admin=True)
@require_POST
def user_create(request):
    form = UserCreateForm(request.POST)
    if form.is_valid():
        user = form.save()
        audit(request, "utworzenie konta", "user", user,
              details=f"rola: {role_name(user)}; ekrany: {scope_description(user)}")
        messages.success(request, f"Dodano użytkownika „{user.username}”.")
    else:
        messages.error(request, "; ".join(e for errs in form.errors.values() for e in errs))
    return redirect(f"{reverse('panel:settings')}?sekcja=uzytkownicy")


@panel_view(admin=True)
@require_POST
def user_update(request, pk):
    user = get_object_or_404(get_user_model(), pk=pk)
    action = request.POST.get("action")
    if user == request.user and action in ("deactivate", "operator"):
        messages.error(request, "Nie możesz odebrać uprawnień ani zablokować własnego konta.")
    elif action in ("admin", "operator"):
        user.groups.remove(*AuthGroup.objects.filter(name__in=[ADMIN_GROUP, OPERATOR_GROUP]))
        user.groups.add(AuthGroup.objects.get(name=ADMIN_GROUP if action == "admin" else OPERATOR_GROUP))
        details = f"nowa rola: {role_name(user)}"
        if action == "admin" and UserScope.objects.filter(user=user).exists():
            set_scope(user, None)  # administrator i tak widzi wszystko; nie zostawiamy uśpionego ograniczenia
            details += "; zdjęto ograniczenie do grup"
        audit(request, "zmiana roli", "user", user, details=details)
        messages.success(request, f"Zmieniono rolę „{user.username}”.")
    elif action == "scope":
        form = ScopeForm(request.POST, prefix=f"u{user.pk}")
        if is_admin(user):
            messages.error(request, "Administrator zawsze widzi wszystkie ekrany; ograniczenie dotyczy operatorów.")
        elif form.is_valid():
            before = scope_description(user)
            set_scope(user, form.cleaned_data["scope_groups"] if form.cleaned_data["limit"] else None)
            after = scope_description(user)
            if before != after:
                audit(request, "zmiana zakresu ekranów", "user", user, details=f"{before} → {after}")
            messages.success(request, f"„{user.username}”: {after}.")
        else:
            messages.error(request, "; ".join(e for errs in form.errors.values() for e in errs))
    elif action == "deactivate":
        user.is_active = False
        user.save(update_fields=["is_active"])
        audit(request, "blokada konta", "user", user)
        messages.success(request, f"Zablokowano konto „{user.username}”.")
    elif action == "activate":
        user.is_active = True
        user.save(update_fields=["is_active"])
        audit(request, "odblokowanie konta", "user", user)
        messages.success(request, f"Odblokowano konto „{user.username}”.")
    return redirect(f"{reverse('panel:settings')}?sekcja=uzytkownicy")


def profile_rows():
    """Profile z liczbą ekranów (domyślny liczy też ekrany bez wybranego profilu) i stanem wersji filmów."""
    no_profile = Device.objects.filter(profile=None).count()
    states = {}
    for profile_id, status, n in (Rendition.objects.exclude(profile=None).values_list("profile_id", "status")
                                  .annotate(n=Count("id"))):
        states.setdefault(profile_id, {})[status] = n
    rows = []
    for p in DisplayProfile.objects.annotate(n=Count("device")).order_by("-is_default", "name"):
        p.devices = p.n + (no_profile if p.is_default else 0)
        st = states.get(p.pk, {})
        p.ready, p.busy, p.failed = (st.get(Media.Status.READY, 0), st.get(Media.Status.PROCESSING, 0),
                                     st.get(Media.Status.FAILED, 0))
        rows.append(p)
    return rows


def _back_to_profiles():
    return redirect(f"{reverse('panel:settings')}?sekcja=profile")


@panel_view(admin=True)
@require_POST
def profile_create(request):
    form = DisplayProfileForm(request.POST)
    if form.is_valid():
        profile = form.save()
        if not DisplayProfile.objects.filter(is_default=True).exists():
            profile.make_default()
        audit(request, "utworzenie", "profile", profile)
        transaction.on_commit(lambda: prepare_profile.delay(profile.pk))
        messages.success(request, f"Dodano profil „{profile.name}”. Filmy większe niż {profile.width}×{profile.height} "
                                  "serwer zmniejszy w tle; do tego czasu ekrany z tym profilem grają oryginały.")
    else:
        messages.error(request, "; ".join(e for errs in form.errors.values() for e in errs))
    return _back_to_profiles()


@panel_view(admin=True)
@require_POST
def profile_default(request, pk):
    profile = get_object_or_404(DisplayProfile, pk=pk)
    profile.make_default()
    audit(request, "ustawienie domyślnego", "profile", profile)
    messages.success(request, f"Profil „{profile.name}” jest teraz domyślny dla ekranów bez wybranego profilu.")
    return _back_to_profiles()


@panel_view(admin=True)
@require_POST
def profile_retry(request, pk):
    """Ponowna próba wersji z błędem (np. po braku miejsca na dysku)."""
    profile = get_object_or_404(DisplayProfile, pk=pk)
    Rendition.objects.filter(profile=profile, status=Media.Status.FAILED).delete()
    transaction.on_commit(lambda: prepare_profile.delay(profile.pk))
    messages.success(request, f"Ponawiam przygotowanie filmów dla profilu „{profile.name}”.")
    return _back_to_profiles()


@panel_view(admin=True)
@require_POST
def profile_delete(request, pk):
    profile = get_object_or_404(DisplayProfile, pk=pk)
    if profile.is_default:
        messages.error(request, "Nie można usunąć profilu domyślnego. Najpierw ustaw jako domyślny inny profil.")
        return _back_to_profiles()
    profile.delete()
    audit(request, "usunięcie", "profile", object_id=pk, object_repr=profile.name)
    messages.success(request, f"Usunięto profil „{profile.name}”. Ekrany z tym profilem przechodzą na profil domyślny.")
    return _back_to_profiles()
