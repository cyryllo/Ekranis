# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Role w panelu.

- Administrator: wszystko (superuser albo grupa „Administratorzy”).
- Operator treści: pulpit, biblioteka mediów, playlisty, harmonogram (grupa „Operatorzy treści”).
"""

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.utils.translation import gettext as _

ADMIN_GROUP = "Administratorzy"
OPERATOR_GROUP = "Operatorzy treści"


def is_admin(user):
    return bool(user and user.is_authenticated and user.is_active
                and (user.is_superuser or user.groups.filter(name=ADMIN_GROUP).exists()))


def can_use_panel(user):
    return bool(user and user.is_authenticated and user.is_active
                and (is_admin(user) or user.groups.filter(name=OPERATOR_GROUP).exists()))


def role_name(user):
    if is_admin(user):
        return _("Administrator")
    if can_use_panel(user):
        return _("Operator treści")
    return _("Brak dostępu")


def panel_view(admin=False):
    """Widok panelu: wymaga logowania, roli w panelu, a dla admin=True roli administratora."""

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not can_use_panel(request.user):
                raise PermissionDenied(_("Brak dostępu do panelu."))
            if admin and not is_admin(request.user):
                raise PermissionDenied(_("Ta część panelu jest tylko dla administratorów."))
            return view(request, *args, **kwargs)

        return login_required(wrapper, login_url="panel:login")

    return decorator
