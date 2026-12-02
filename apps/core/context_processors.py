from django.conf import settings


def entorno(request):
    return {"ADMIN_URL": "/" + settings.ADMIN_URL}
