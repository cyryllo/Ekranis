# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from django.conf import settings
from django.views.decorators.http import require_POST

from ..middleware import SUPPORTED
from ..models import UserPreference
from .common import redirect_next


@require_POST
def set_language(request):
    """Zmiana języka panelu: zalogowanemu zapisuje wybór na koncie, każdemu ustawia ciasteczko
    (strona logowania po wylogowaniu zostaje w tym samym języku). Pusty wybór = język serwera."""
    language = request.POST.get("language", "")
    if language not in SUPPORTED:
        language = ""
    if request.user.is_authenticated:
        UserPreference.objects.update_or_create(user=request.user, defaults={"language": language})
    response = redirect_next(request, "panel:dashboard")
    if language:
        response.set_cookie(settings.LANGUAGE_COOKIE_NAME, language, max_age=settings.LANGUAGE_COOKIE_AGE,
                            samesite="Lax", secure=request.is_secure())
    else:
        response.delete_cookie(settings.LANGUAGE_COOKIE_NAME)
    return response
