from django.http import HttpResponse
from django.utils.cache import add_never_cache_headers

# The largest request body: the chat list the laptop posts is a few hundred KB at most.
MAX_REQUEST_BYTES = 2 * 1024 * 1024


def request_size_limit(get_response):
    def middleware(request):
        try:
            length = int(request.META.get("CONTENT_LENGTH") or 0)
        except ValueError:
            length = 0
        if length > MAX_REQUEST_BYTES:
            return HttpResponse("The upload is too large.", status=413)
        return get_response(request)

    return middleware


def private_pages(get_response):
    """Signed-in pages are never stored by browsers or proxies."""

    def middleware(request):
        response = get_response(request)
        if request.user.is_authenticated and not response.has_header("Cache-Control"):
            add_never_cache_headers(response)
        return response

    return middleware


PERMISSIONS_POLICY = "camera=(), microphone=(), geolocation=(), payment=(), usb=()"


def browser_feature_limits(get_response):
    """Turn off browser features the app never uses, and keep every response
    from being loaded by other sites."""

    def middleware(request):
        response = get_response(request)
        response["Permissions-Policy"] = PERMISSIONS_POLICY
        response["Cross-Origin-Resource-Policy"] = "same-origin"
        return response

    return middleware
