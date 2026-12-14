# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.utils import translation
from django.utils.cache import patch_vary_headers

SUPPORTED = {code for code, _name in settings.LANGUAGES}


def user_language(user):
    """Język wybrany przez użytkownika albo pusty tekst (= domyślny serwera)."""
    try:
        language = user.ekranis_preference.language
    except (AttributeError, ObjectDoesNotExist):
        return ""
    return language if language in SUPPORTED else ""


def language_for(request):
    """Zalogowany: jego wybór albo język serwera. Niezalogowany (logowanie): ciasteczko, potem przeglądarka.
    API ekranów zawsze w języku serwera."""
    if request.path.startswith("/api/"):
        return settings.LANGUAGE_CODE
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        return user_language(user) or settings.LANGUAGE_CODE
    language = translation.get_language_from_request(request)
    return language if language in SUPPORTED else settings.LANGUAGE_CODE


class LanguageMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        language = language_for(request)
        translation.activate(language)
        request.LANGUAGE_CODE = language
        response = self.get_response(request)
        patch_vary_headers(response, ("Accept-Language", "Cookie"))
        response.headers.setdefault("Content-Language", language)
        return response
