from datetime import date

import factory
from django.contrib.auth import get_user_model

from apps.sacramentos.models import Libro, PartidaBautismo, Persona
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


class LibroFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Libro

    parroquia = factory.SubFactory(ParroquiaFactory)
    tipo_sacramento = "BAUTISMO"
    numero = factory.Sequence(lambda n: n + 1)


class PersonaFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Persona

    nombres = "Juan Carlos"
    apellido_paterno = "Soto"
    apellido_materno = "Valdés"


class PartidaBautismoFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = PartidaBautismo

    libro = factory.SubFactory(LibroFactory)
    numero_partida = factory.Sequence(lambda n: n + 1)
    fecha_sacramento = date(1990, 5, 1)
    persona = factory.SubFactory(PersonaFactory)


def usuario_con_rol(rol, *parroquias, **kwargs):
    """Usuario del grupo ``rol`` (los grupos los crea una migración de datos)."""
    from django.contrib.auth.models import Group

    usuario = UsuarioFactory(**kwargs)
    usuario.groups.add(Group.objects.get(name=rol))
    usuario.parroquias.add(*parroquias)
    return usuario
