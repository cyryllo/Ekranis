# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Kreator dodawania urządzenia: dane → plik rejestracyjny → instalacja → akceptacja.

Jawny token istnieje tylko w sesji osoby, która go wygenerowała (do pobrania
pliku); w bazie jest wyłącznie jego hash.
"""

import csv
import io
import json
import zipfile

from django.conf import settings
from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from devices.enroll_file import build_enroll_payload, enroll_filename
from devices.install_script import InstallScriptError, build_install_script, install_script_filename
from devices.lookup import find_group
from devices.models import EnrollmentToken, Group

from ..access import panel_view
from ..audit import audit
from ..forms import BulkEnrollForm, EnrollForm

SESSION_KEY = "enroll"
BULK_KEY = "enroll_bulk"
STEPS = [gettext_lazy("Dane ekranu"), gettext_lazy("Pliki instalacyjne"), gettext_lazy("Instalacja na ekranie"),
         gettext_lazy("Akceptacja")]
MAX_BULK_ROWS = 200


def _steps(current):
    return [{"n": i + 1, "label": label, "cls": "done" if i + 1 < current else ("cur" if i + 1 == current else "")}
            for i, label in enumerate(STEPS)]


def _nfs_source():
    host = settings.EKRANIS_NFS_HOST or settings.EKRANIS_PUBLIC_URL.split("://", 1)[-1].split("/", 1)[0].split(":", 1)[0]
    return f"{host}:{settings.EKRANIS_NFS_EXPORT_PATH}"


def _script(payload):
    return build_install_script(payload, _nfs_source() if settings.EKRANIS_NFS_ENABLED else "")


@panel_view(admin=True)
def enroll(request):
    if request.GET.get("tryb") == "csv":
        return _bulk(request)

    raw_step = request.GET.get("krok", "1")
    step = int(raw_step) if raw_step in {"1", "2", "3", "4"} else 1
    state = request.session.get(SESSION_KEY)

    form = EnrollForm()
    if step == 1 and request.method == "POST":
        form = EnrollForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            token, plain = EnrollmentToken.create(name=data["name"], group=data["group"], user=request.user,
                                                  ttl_days=data["ttl_days"], rotation=data["rotation"])
            audit(request, "utworzenie pliku rejestracyjnego", "enroll", token, object_repr=token.suggested_name,
                  details=_("grupa: %(group)s, obrót %(rotation)s°, ważny do %(expires)s") % {
                      "group": token.group or "—", "rotation": token.rotation,
                      "expires": f"{token.expires_at:%d.%m.%Y}"})
            request.session[SESSION_KEY] = {
                "token_id": token.pk,
                "payload": build_enroll_payload(token, plain),
                "filename": enroll_filename(token.suggested_name),
            }
            return redirect(f"{reverse('panel:enroll')}?krok=2")

    if step > 1 and not state:
        messages.info(request, _("Zacznij od wpisania danych nowego ekranu."))
        return redirect("panel:enroll")

    token = None
    if state:
        token = EnrollmentToken.objects.select_related("group", "device").filter(pk=state["token_id"]).first()
    context = {
        "step": step,
        "steps": _steps(step),
        "form": form,
        "token": token,
        "filename": (state or {}).get("filename", ""),
        "script_name": install_script_filename(token.suggested_name) if token else "",
        "nfs_enabled": settings.EKRANIS_NFS_ENABLED,
        "nfs_source": _nfs_source(),
        "mode": "single",
    }
    return render(request, "panel/enroll.html", context)


@panel_view(admin=True)
def enroll_download(request):
    state = request.session.get(SESSION_KEY)
    if not state:
        messages.error(request, _("Plik już nie jest dostępny. Wygeneruj nowy."))
        return redirect("panel:enroll")
    body = json.dumps(state["payload"], indent=2, ensure_ascii=False)
    response = HttpResponse(body, content_type="application/json; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{state["filename"]}"'
    return response


@panel_view(admin=True)
def enroll_download_script(request):
    """Skrypt instalacyjny ekranu z wbudowanym plikiem rejestracyjnym (instalacja agenta z repozytorium serwera)."""
    state = request.session.get(SESSION_KEY)
    if not state:
        messages.error(request, _("Plik już nie jest dostępny. Wygeneruj nowy."))
        return redirect("panel:enroll")
    try:
        body = _script(state["payload"])
    except InstallScriptError as exc:
        messages.error(request, _("Nie udało się przygotować skryptu: %(error)s. "
                                  "Użyj pliku rejestracyjnego i paczki .deb.") % {"error": exc})
        return redirect(f"{reverse('panel:enroll')}?krok=2")
    response = HttpResponse(body, content_type="text/x-shellscript; charset=utf-8")
    response["Content-Disposition"] = (
        f'attachment; filename="{install_script_filename(state["payload"].get("suggested_name"))}"')
    return response


@panel_view(admin=True)
def enroll_status(request):
    """Fragment HTMX: czy urządzenie już się zgłosiło z tego pliku."""
    state = request.session.get(SESSION_KEY)
    token = None
    if state:
        token = EnrollmentToken.objects.select_related("device").filter(pk=state["token_id"]).first()
    return render(request, "panel/_enroll_status.html", {"token": token})


@panel_view(admin=True)
def enroll_reset(request):
    request.session.pop(SESSION_KEY, None)
    request.session.pop(BULK_KEY, None)
    if request.GET.get("tryb") == "csv":
        return redirect(f"{reverse('panel:enroll')}?tryb=csv")
    return redirect("panel:enroll")


# --- tryb hurtowy (CSV) ------------------------------------------------------

def parse_csv(uploaded):
    text = uploaded.read().decode("utf-8-sig", errors="replace")
    sample = text[:2048]
    delimiter = ";" if sample.count(";") > sample.count(",") else ","
    rows = []
    for record in csv.reader(io.StringIO(text), delimiter=delimiter):
        if not record or not any(cell.strip() for cell in record):
            continue
        name = record[0].strip()
        if not rows and name.lower() in ("nazwa", "name"):
            continue  # nagłówek
        group_text = record[1].strip() if len(record) > 1 else ""
        rotation_text = (record[2].strip() if len(record) > 2 else "0").replace("°", "") or "0"
        group, error = find_group(group_text)
        if not name:
            error = _("Brak nazwy")
        elif len(name) > 100:
            error = _("Nazwa dłuższa niż 100 znaków")
        if rotation_text not in ("0", "90", "180", "270"):
            error = error or _("Obrót musi być 0, 90, 180 albo 270")
        rows.append({"name": name, "group": group_text, "group_id": group.pk if group else None,
                     "rotation": int(rotation_text) if rotation_text.isdigit() else 0, "error": error or ""})
        if len(rows) >= MAX_BULK_ROWS:
            break
    return rows


def _bulk(request):
    rows = request.session.get(BULK_KEY) or []
    form = BulkEnrollForm()
    if request.method == "POST":
        if "generate" in request.POST:
            valid = [r for r in rows if not r["error"]]
            if not valid:
                messages.error(request, _("Brak poprawnych wierszy do wygenerowania."))
                return redirect(f"{reverse('panel:enroll')}?tryb=csv")
            buffer = io.BytesIO()
            used = set()
            with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
                for row in valid:
                    group = Group.objects.filter(pk=row["group_id"]).first() if row["group_id"] else None
                    token, plain = EnrollmentToken.create(name=row["name"], group=group, user=request.user,
                                                          rotation=row["rotation"])
                    filename = enroll_filename(row["name"])
                    stem, counter = filename[:-5], 2
                    while filename in used:
                        filename = f"{stem}-{counter}.json"
                        counter += 1
                    used.add(filename)
                    payload = build_enroll_payload(token, plain)
                    archive.writestr(filename, json.dumps(payload, indent=2, ensure_ascii=False))
                    try:  # obok pliku: skrypt instalacyjny z tym samym tokenem
                        archive.writestr("ekranis-install-" + filename[len("ekranis-enroll-"):-5] + ".sh",
                                         _script(payload))
                    except InstallScriptError:
                        pass
            request.session.pop(BULK_KEY, None)
            audit(request, "utworzenie plików rejestracyjnych (CSV)", "enroll",
                  object_repr=", ".join(r["name"] for r in valid), details=f"{len(valid)} plików")
            response = HttpResponse(buffer.getvalue(), content_type="application/zip")
            response["Content-Disposition"] = 'attachment; filename="ekranis-enroll.zip"'
            return response
        form = BulkEnrollForm(request.POST, request.FILES)
        if form.is_valid():
            rows = parse_csv(form.cleaned_data["csv_file"])
            request.session[BULK_KEY] = rows
            return redirect(f"{reverse('panel:enroll')}?tryb=csv")
    context = {
        "mode": "csv",
        "form": form,
        "rows": rows,
        "valid_count": sum(1 for r in rows if not r["error"]),
    }
    return render(request, "panel/enroll_bulk.html", context)


@panel_view(admin=True)
def enroll_csv_template(request):
    if get_language() == "en":
        body = "name;group;rotation\nReception-TV2;Building A / Reception;90\nHall C;Building A;0\n"
        filename = "devices-template.csv"
    else:
        body = "nazwa;grupa;obrot\nRecepcja-TV2;Budynek A / Recepcja;90\nHol C;Budynek A;0\n"
        filename = "wzor-urzadzenia.csv"
    response = HttpResponse(body.encode("utf-8-sig"), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response
