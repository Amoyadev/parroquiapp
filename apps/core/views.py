from django.db import transaction
from django.http import HttpResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET


@require_GET
@never_cache
@transaction.non_atomic_requests
def health(request):
    """Comprobación de vida: sin datos y sin autenticación."""
    return HttpResponse("ok", content_type="text/plain")
