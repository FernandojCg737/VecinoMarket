from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from apps.inventario.models import InventarioSucursal, Sucursal


def descontar_stock(producto_id, cantidad, sucursal_id=None):
    inventario = InventarioSucursal.objects.select_for_update(of=('self',)).filter(
        producto_id=producto_id, cantidad_disponible__gte=cantidad,
        sucursal__empresa_id=F('producto__empresa_id'),
    )
    if sucursal_id:
        inventario = inventario.filter(sucursal_id=sucursal_id)
    registro = inventario.order_by('-cantidad_disponible', 'pk').first()
    if registro is None:
        return None
    registro.cantidad_disponible -= cantidad
    registro.save(update_fields=['cantidad_disponible'])
    return registro.sucursal_id


def sucursales_restitucion(pedido):
    items = list(pedido.items.prefetch_related('combo_detalles').order_by('id'))
    opciones = {}
    for item in items:
        if item.combo_id and not item.producto_id:
            # Los combos devuelven stock por sus líneas hijas en combo_detalles
            detalles = list(item.combo_detalles.all())
            prod_id_ref = detalles[0].producto_id if detalles else None
            origen = (detalles[0].sucursal_stock_id if detalles else None) or pedido.sucursal_recojo_id
        else:
            prod_id_ref = item.producto_id
            origen = item.sucursal_stock_id or pedido.sucursal_recojo_id

        if origen:
            opciones[item.pk] = list(Sucursal.objects.filter(
                pk=origen, empresa_id=pedido.empresa_id,
            ).values_list('id', flat=True))
        elif prod_id_ref:
            opciones[item.pk] = list(Sucursal.objects.filter(empresa_id=pedido.empresa_id).filter(
                Q(inventarios__producto_id=prod_id_ref) | Q(estado=Sucursal.Estado.ACTIVA),
            ).distinct().order_by('id').values_list('id', flat=True))
        else:
            opciones[item.pk] = []
    return items, opciones


@transaction.atomic
def _restituir_stock_orden(orden, *, pedido=None, sucursales=None):
    pedidos = [pedido] if pedido is not None else orden.pedidos.order_by('id')
    for actual in pedidos:
        items, opciones = sucursales_restitucion(actual)
        for item in items:
            if item.combo_id and not item.producto_id:
                for det in item.combo_detalles.all():
                    suc_id = det.sucursal_stock_id or actual.sucursal_recojo_id
                    if not suc_id:
                        ids = opciones.get(item.pk, [])
                        suc_id = (sucursales or {}).get(str(item.pk)) or (ids[0] if ids else None)
                    if not suc_id:
                        continue
                    registro, _ = InventarioSucursal.objects.get_or_create(
                        producto_id=det.producto_id, sucursal_id=suc_id,
                    )
                    InventarioSucursal.objects.filter(pk=registro.pk).update(
                        cantidad_disponible=F('cantidad_disponible') + det.cantidad,
                        actualizado_en=timezone.now(),
                    )
                continue

            ids = opciones[item.pk]
            sucursal_id = (sucursales or {}).get(str(item.pk))
            if not sucursal_id:
                if len(ids) == 1:
                    sucursal_id = ids[0]
                elif pedido is None:
                    sucursal_id = InventarioSucursal.objects.filter(
                        producto_id=item.producto_id, sucursal_id__in=ids,
                    ).order_by('-cantidad_disponible', 'pk').values_list('sucursal_id', flat=True).first()
            if sucursal_id not in ids:
                if pedido is None:
                    continue
                raise ValueError(f'Indica la sucursal de origen del artículo {item.pk}.')

            registro, _ = InventarioSucursal.objects.get_or_create(
                producto_id=item.producto_id, sucursal_id=sucursal_id,
            )
            InventarioSucursal.objects.filter(pk=registro.pk).update(
                cantidad_disponible=F('cantidad_disponible') + item.cantidad,
                actualizado_en=timezone.now(),
            )
