import factory
from django.contrib.auth import get_user_model

from apps.territorial.models import Diocesis, Parroquia


class DiocesisFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Diocesis
        django_get_or_create = ("codigo",)

    nombre = "Diócesis de prueba"
    codigo = "DIO-T"


class ParroquiaFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Parroquia

    diocesis = factory.SubFactory(DiocesisFactory)
    nombre = factory.Sequence(lambda n: f"Parroquia {n}")
    codigo = factory.Sequence(lambda n: f"P{n:03d}")


class UsuarioFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = get_user_model()
        skip_postgeneration_save = True

    username = factory.Sequence(lambda n: f"usuario{n}")

    @factory.post_generation
    def password(self, create, extracted, **kwargs):
        self.set_password(extracted or "clave-de-prueba-123")
        if create:
            self.save()
