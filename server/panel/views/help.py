# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Pomoc w panelu: kafle tematów, strona tematu (jedna kolumna, kroki ze zrzutami) i wyszukiwarka."""

from django.conf import settings
from django.http import Http404
from django.shortcuts import render
from django.utils.safestring import mark_safe

from ..access import is_admin, panel_view
from ..help_topics import render_topic, search, visible_topics


@panel_view()
def help_page(request):
    admin = is_admin(request.user)
    topics = visible_topics(admin)
    query = request.GET.get("q", "").strip()[:100]
    return render(request, "panel/help_index.html", {
        "query": query,
        "results": search(query, topics) if query else [],
        "everyday": [t for t in topics if not t.admin_only],
        "admin_topics": [t for t in topics if t.admin_only],
        "support": settings.EKRANIS_SUPPORT_CONTACT,
    })


@panel_view()
def help_topic(request, slug):
    topics = visible_topics(is_admin(request.user))
    index = next((i for i, t in enumerate(topics) if t.slug == slug), None)
    if index is None:
        raise Http404
    topic = topics[index]
    _, body, toc = render_topic(topic, request)
    return render(request, "panel/help_topic.html", {
        "topic": topic, "body": mark_safe(body), "toc": toc,
        "prev": topics[index - 1] if index > 0 else None,
        "next": topics[index + 1] if index + 1 < len(topics) else None,
    })
