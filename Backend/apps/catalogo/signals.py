from decimal import Decimal

from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import HistorialPrecioProducto, Producto


def registrar_precio_si_cambio(producto, motivo='Actualización de catálogo'):
    precio_efectivo = (
        producto.precio_descuento if producto.precio_descuento is not None else producto.precio
    )
    ultimo = (
        HistorialPrecioProducto.objects.filter(producto_id=producto.id)
        .order_by('-registrado_en', '-id')
        .first()
    )
    if ultimo is not None and Decimal(ultimo.precio_efectivo) == Decimal(precio_efectivo):
        return
    HistorialPrecioProducto.objects.create(
        producto=producto,
        precio=producto.precio,
        precio_descuento=producto.precio_descuento,
        precio_efectivo=precio_efectivo,
        motivo='Registro inicial' if ultimo is None else motivo,
    )


@receiver(post_save, sender=Producto)
def _producto_post_save_historial_precio(sender, instance, created, **kwargs):
    motivo = 'Registro inicial' if created else (
        'Promoción aplicada' if instance.precio_descuento is not None else 'Actualización de catálogo'
    )
    registrar_precio_si_cambio(instance, motivo=motivo)
