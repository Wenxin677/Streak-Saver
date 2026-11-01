"""Installable app: the manifest, the service worker and the offline page.

All three are public and identical for everyone; none holds user data.
"""

from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

# Colours of app.css: --bg (light background) and --ink.
BACKGROUND = "#f6f7f9"
THEME = "#171c22"

MANIFEST = {
    "name": "Streak Saver",
    "short_name": "Streaks",
    "start_url": "/",
    "display": "standalone",
    "background_color": BACKGROUND,
    "theme_color": THEME,
    "icons": [
        {"src": "/static/img/icon-192.png", "sizes": "192x192", "type": "image/png"},
        {
            "src": "/static/img/icon-512.png",
            "sizes": "512x512",
            "type": "image/png",
            "purpose": "any maskable",
        },
    ],
}


@require_GET
def manifest(request):
    return JsonResponse(MANIFEST, content_type="application/manifest+json")


@require_GET
def service_worker(request):
    response = render(request, "pwa/sw.js", content_type="application/javascript")
    response["Service-Worker-Allowed"] = "/"
    response["Cache-Control"] = "no-cache"
    return response


@require_GET
def offline(request):
    return render(request, "pwa/offline.html")
