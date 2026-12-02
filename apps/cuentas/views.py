from django.http import HttpResponse


def respuesta_bloqueo(request, credentials, *args, **kwargs):
    return HttpResponse("Cuenta bloqueada temporalmente.", status=403)
