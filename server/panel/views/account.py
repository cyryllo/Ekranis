# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Strona „Moje konto”: dane zalogowanego użytkownika i zmiana własnego hasła."""
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _

from ..access import panel_view
from ..audit import audit
from ..forms import AccountPasswordForm


@panel_view()
def account(request):
    if request.method == "POST":
        form = AccountPasswordForm(request.user, request.POST)
        if form.is_valid():
            user = form.save()
            update_session_auth_hash(request, user)  # bez tego zmiana hasła wylogowałaby z bieżącej sesji
            audit(request, "zmiana własnego hasła", "user", user)
            messages.success(request, _("Hasło zostało zmienione."))
            return redirect("panel:account")
    else:
        form = AccountPasswordForm(request.user)
    return render(request, "panel/account.html", {"form": form})
