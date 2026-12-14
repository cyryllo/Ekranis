# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import render

from ..access import panel_view
from ..audit import TYPES
from ..models import AuditLog


@panel_view(admin=True)
def audit_log(request):
    entries = AuditLog.objects.all()
    user = request.GET.get("kto", "")
    kind = request.GET.get("rodzaj", "")
    q = request.GET.get("q", "").strip()
    if user:
        entries = entries.filter(username=user)
    if kind in TYPES:
        entries = entries.filter(object_type=kind)
    if q:
        entries = entries.filter(Q(object_repr__icontains=q) | Q(details__icontains=q) | Q(action__icontains=q))
    context = {
        "page": Paginator(entries, 50).get_page(request.GET.get("strona")),
        "types": TYPES,
        "users": AuditLog.objects.order_by("username").values_list("username", flat=True).distinct(),
        "user": user,
        "kind": kind,
        "q": q,
    }
    return render(request, "panel/audit.html", context)
