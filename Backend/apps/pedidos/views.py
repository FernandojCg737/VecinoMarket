import json
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import connection, transaction
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from requests.exceptions import RequestException
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.auditoria.models import LogAuditoria
from apps.catalogo.models import Producto
from apps.core.utils import get_client_ip
from apps.inventario.models import InventarioSucursal, Sucursal
from apps.pagos.paypal_client import PaypalError
from apps.pagos import paypal_client
from apps.promociones.combos import validar_y_calcular_seleccion_combo
from apps.promociones.models import Combo
from apps.usuarios.models import Comprador, Direccion
from apps.usuarios.permissions import EsAdmin, EsComprador, TienePermisoEmpleado

from .models import Carrito, CarritoItem, Entrega, OrdenCompra, Pago, Pedido, PedidoItem, PedidoItemComboDetalle
from .devoluciones import ORDEN_PAGADA
from .serializers import CarritoDetalleAdminSerializer, EntregaSerializer, PedidoSerializer
from .stock import _restituir_stock_orden, descontar_stock


def _log(request, accion, entidad_id, detalle=None, entidad_afectada='pedido'):
    LogAuditoria.objects.create(
        usuario=request.user,
        accion=accion,
        entidad_afectada=entidad_afectada,
        entidad_id=entidad_id,
        detalle=detalle or {},
        ip_origen=get_client_ip(request),
        user_agent=request.META.get('HTTP_USER_AGENT', ''),
    )


def _crear_notificacion(usuario, tipo, titulo, mensaje, enlace=''):
    try:
        from apps.notificaciones.models import Notificacion
        if usuario:
            Notificacion.objects.create(
                usuario=usuario,
                tipo=tipo,
                titulo=titulo,
                mensaje=mensaje,
                enlace=enlace,
            )
    except Exception:
        pass


class ListaCarritosAdminView(APIView):
    """CU11: el SuperAdmin/Admin ve, en vivo (el frontend re-consulta cada
    pocos segundos), qué está agregando cada comprador a su carrito. Es de
    solo lectura — el único que puede modificar un carrito es el propio
    comprador, desde su sesión de compra."""

    permission_classes = [EsAdmin]

    def get(self, request):
        qs = Carrito.objects.select_related('comprador__usuario').order_by('-actualizado_en')

        estado = request.query_params.get('estado', Carrito.Estado.ABIERTO)
        if estado:
            qs = qs.filter(estado=estado)
        if estado == Carrito.Estado.ABIERTO:
            # CU11: Los carritos abiertos en vivo solo se muestran si tienen productos activos
            qs = qs.filter(items__isnull=False).distinct()

        q = request.query_params.get('q', '').strip()
        if q:
            qs = qs.filter(Q(comprador__usuario__nombre__icontains=q) | Q(comprador__usuario__apellido__icontains=q) | Q(comprador__usuario__email__icontains=q))

        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT carrito_id, COALESCE(SUM(cantidad), 0), COALESCE(SUM(cantidad * precio_unitario), 0)
                FROM pedidos_carritoitem
                GROUP BY carrito_id
            """)
            resumen = {row[0]: {'total_items': row[1], 'total_monto': row[2]} for row in cursor.fetchall()}

        vacio = {'total_items': 0, 'total_monto': 0}
        resultados = [
            {
                'id': c.id,
                'comprador': c.comprador_id,
                'comprador_nombre': f"{c.comprador.usuario.nombre} {c.comprador.usuario.apellido}".strip() if (c.comprador.usuario.nombre or c.comprador.usuario.apellido) else c.comprador.usuario.email,
                'comprador_email': c.comprador.usuario.email,
                'estado': c.estado,
                'creado_en': c.creado_en,
                'actualizado_en': c.actualizado_en,
                **resumen.get(c.id, vacio),
            }
            for c in qs
        ]
        return Response(resultados)


class DetalleCarritoAdminView(generics.RetrieveAPIView):
    """CU11: detalle de un carrito (sus ítems) — solo lectura."""

    permission_classes = [EsAdmin]
    serializer_class = CarritoDetalleAdminSerializer
    queryset = Carrito.objects.select_related('comprador__usuario').prefetch_related('items__producto', 'items__combo__empresa')


class SincronizarMiCarritoView(APIView):
    """CU11 + CU31: el comprador sincroniza su carrito en vivo con la base de datos
    (productos individuales y combos armados)."""

    permission_classes = [EsComprador]

    def get(self, request):
        comprador = get_object_or_404(Comprador, usuario=request.user)
        carrito = Carrito.objects.filter(comprador=comprador, estado=Carrito.Estado.ABIERTO).order_by('-actualizado_en').first()
        if not carrito:
            return Response({'items': [], 'carrito_id': None})

        items = []
        qs_items = (
            carrito.items.select_related('producto__empresa', 'combo__empresa')
            .prefetch_related('producto__imagenes', 'combo__productos__imagenes')
            .all()
        )
        for it in qs_items:
            if it.combo_id:
                img_url = it.combo.imagen_url or ''
                if not img_url:
                    first_prod = it.combo.productos.first()
                    first_img = first_prod.imagenes.first() if first_prod else None
                    if first_img:
                        img_url = first_img.url_efectiva
                det_txt = ', '.join(f'{s.get("nombre", "")} x{s.get("cantidad", 1)}' for s in (it.seleccion_combo or []))
                items.append({
                    'id': f'combo-{it.combo.id}-{it.id}',
                    'tipo': 'combo',
                    'combo_id': it.combo.id,
                    'seleccion': it.seleccion_combo or [],
                    'nombre': it.combo.nombre,
                    'detalle': det_txt,
                    'precio': float(it.precio_unitario),
                    'imagen': img_url,
                    'empresa': it.combo.empresa.razon_social if it.combo.empresa else '',
                    'empresaId': it.combo.empresa_id,
                    'cantidad': it.cantidad,
                })
            elif it.producto_id:
                first_img = it.producto.imagenes.first()
                img_url = (first_img.archivo.url if first_img.archivo else first_img.url) if first_img else ''
                items.append({
                    'id': it.producto.id,
                    'tipo': 'producto',
                    'nombre': it.producto.nombre,
                    'precio': float(it.precio_unitario),
                    'imagen': img_url,
                    'empresa': it.producto.empresa.razon_social if it.producto.empresa else '',
                    'empresaId': it.producto.empresa_id,
                    'cantidad': it.cantidad,
                })
        return Response({'items': items, 'carrito_id': carrito.id})

    def post(self, request):
        comprador = get_object_or_404(Comprador, usuario=request.user)
        items_data = request.data.get('items', [])
        p_ids = [
            it.get('producto_id') or it.get('id')
            for it in items_data
            if not it.get('combo_id') and it.get('tipo') != 'combo' and isinstance(it.get('producto_id') or it.get('id'), int)
        ]
        c_ids = [it.get('combo_id') for it in items_data if it.get('combo_id')]
        productos_validos = {p.id: p for p in Producto.objects.filter(id__in=p_ids, estado=Producto.Estado.ACTIVO)}
        combos_validos = {c.id: c for c in Combo.objects.filter(id__in=c_ids, activo=True, estado=Combo.Estado.ACTIVA)}

        with transaction.atomic():
            if not items_data or (not productos_validos and not combos_validos):
                Carrito.objects.filter(comprador=comprador, estado=Carrito.Estado.ABIERTO).delete()
                return Response({'detail': 'Carrito vaciado y eliminado.', 'total_items': 0, 'carrito_id': None})

            carrito, _ = Carrito.objects.get_or_create(
                comprador=comprador,
                estado=Carrito.Estado.ABIERTO,
                defaults={'estado': Carrito.Estado.ABIERTO}
            )
            carrito.items.all().delete()

            nuevos_items = []
            for it in items_data:
                cantidad = int(it.get('cantidad', 1) or 0)
                if cantidad <= 0:
                    continue
                combo_id = it.get('combo_id')
                if combo_id and combo_id in combos_validos:
                    combo = combos_validos[combo_id]
                    nuevos_items.append(CarritoItem(
                        carrito=carrito,
                        combo=combo,
                        seleccion_combo=it.get('seleccion') or [],
                        cantidad=cantidad,
                        precio_unitario=combo.precio_fijo,
                    ))
                    continue

                producto_id = it.get('producto_id') or it.get('id')
                if isinstance(producto_id, int) and producto_id in productos_validos:
                    prod = productos_validos[producto_id]
                    precio = it.get('precio') or it.get('precio_unitario') or prod.precio_descuento or prod.precio
                    nuevos_items.append(CarritoItem(
                        carrito=carrito,
                        producto=prod,
                        cantidad=cantidad,
                        precio_unitario=Decimal(str(precio)),
                    ))

            if nuevos_items:
                CarritoItem.objects.bulk_create(nuevos_items)
            else:
                carrito.delete()
                return Response({'detail': 'Carrito sin ítems válidos eliminado.', 'total_items': 0, 'carrito_id': None})

            carrito.save(update_fields=['actualizado_en'])

        return Response({'detail': 'Carrito sincronizado en tiempo real.', 'total_items': len(nuevos_items), 'carrito_id': carrito.id})


class PedidoPagination(PageNumberPagination):
    page_size = 30
    page_size_query_param = 'page_size'
    max_page_size = 100


def _pedidos_queryset():
    return (
        Pedido.objects.select_related('empresa', 'orden_compra__comprador__usuario', 'devolucion')
        .prefetch_related('items__producto', 'items__combo', 'items__combo_detalles__producto')
        .order_by('-creado_en')
    )


def _filtrar_pedidos(qs, params):
    """CU12: 'tipo=pedido' (solo órdenes QR pendientes de verificación) vs 'tipo=venta'
    (estado_pago PAGADO con estados confirmados/en curso/entregados)."""
    tipo = params.get('tipo')
    if tipo == 'pedido':
        # Solo pedidos QR donde el comprador subió su comprobante y está por verificarse
        qs = qs.filter(
            orden_compra__metodo_pago=OrdenCompra.MetodoPago.QR,
            orden_compra__estado_pago=OrdenCompra.EstadoPago.PENDIENTE,
            estado=Pedido.Estado.PENDIENTE,
        )
    elif tipo == 'venta':
        qs = qs.filter(
            orden_compra__estado_pago__in=ORDEN_PAGADA,
            estado__in=[
                Pedido.Estado.CONFIRMADO,
                Pedido.Estado.EN_PREPARACION,
                Pedido.Estado.ENVIADO,
                Pedido.Estado.ENTREGADO,
            ],
        )
    else:
        # Excluir órdenes de pasarelas de pago no concluidas o abandonadas
        qs = qs.filter(
            Q(
                orden_compra__estado_pago__in=ORDEN_PAGADA,
                estado__in=[
                    Pedido.Estado.CONFIRMADO,
                    Pedido.Estado.EN_PREPARACION,
                    Pedido.Estado.ENVIADO,
                    Pedido.Estado.ENTREGADO,
                ],
            ) | Q(estado=Pedido.Estado.DEVUELTO) |
            Q(
                orden_compra__metodo_pago=OrdenCompra.MetodoPago.QR,
                orden_compra__estado_pago=OrdenCompra.EstadoPago.PENDIENTE,
                estado=Pedido.Estado.PENDIENTE,
            )
        )

    estado = params.get('estado')
    if estado:
        qs = qs.filter(estado=estado)

    metodo_pago = params.get('metodo_pago')
    if metodo_pago:
        qs = qs.filter(orden_compra__metodo_pago=metodo_pago)

    q = params.get('q', '').strip()
    if q:
        qs = qs.filter(Q(numero_pedido__icontains=q) | Q(orden_compra__comprador__usuario__nombre__icontains=q))

    return qs


def _aplicar_cambios_pedido(request, pedido):
    """Escribe estado (Pedido, ciclo de vida operativo) y/o estado_pago
    (OrdenCompra, lo que decide si es "Pedido" o "Venta") — ambos opcionales
    e independientes entre sí en el mismo PATCH. Además, emite notificaciones
    al comprador sobre el avance del pedido y confirmación del pago."""
    comprador_usuario = (
        pedido.orden_compra.comprador.usuario
        if (pedido.orden_compra and pedido.orden_compra.comprador)
        else None
    )
    empresa_nombre = pedido.empresa.razon_social if pedido.empresa else 'la tienda'

    nuevo_estado = request.data.get('estado')
    nuevo_estado_pago = request.data.get('estado_pago')
    if nuevo_estado == Pedido.Estado.DEVUELTO or nuevo_estado_pago in (
        OrdenCompra.EstadoPago.REEMBOLSADO, OrdenCompra.EstadoPago.REEMBOLSO_PARCIAL,
    ):
        raise ValueError('Gestiona los reembolsos desde Reclamos.')
    if nuevo_estado and nuevo_estado != pedido.estado and hasattr(pedido, 'devolucion'):
        raise ValueError('El estado del pedido está vinculado a un reclamo.')
    if nuevo_estado_pago and nuevo_estado_pago != pedido.orden_compra.estado_pago and (
        pedido.orden_compra.pedidos.filter(devolucion__isnull=False).exists()
    ):
        raise ValueError('El pago está vinculado a un reclamo.')
    if nuevo_estado:
        if nuevo_estado not in Pedido.Estado.values:
            raise ValueError('Estado de pedido inválido.')
        estado_ant = pedido.estado
        pedido.estado = nuevo_estado
        pedido.save(update_fields=['estado'])

        if estado_ant != nuevo_estado and comprador_usuario:
            if nuevo_estado == Pedido.Estado.CONFIRMADO:
                _crear_notificacion(
                    usuario=comprador_usuario,
                    tipo='PEDIDO_CONFIRMADO',
                    titulo='¡Pedido confirmado!',
                    mensaje=f'Tu pedido #{pedido.numero_pedido} de {empresa_nombre} fue confirmado.',
                    enlace='/perfil',
                )
            elif nuevo_estado == Pedido.Estado.EN_PREPARACION:
                _crear_notificacion(
                    usuario=comprador_usuario,
                    tipo='PEDIDO_EN_PREPARACION',
                    titulo='Pedido en preparación',
                    mensaje=f'{empresa_nombre} está preparando tu pedido #{pedido.numero_pedido}.',
                    enlace='/perfil',
                )
            elif nuevo_estado == Pedido.Estado.ENVIADO:
                _crear_notificacion(
                    usuario=comprador_usuario,
                    tipo='PEDIDO_ENVIADO',
                    titulo='Pedido en camino / Listo para entrega',
                    mensaje=f'Tu pedido #{pedido.numero_pedido} de {empresa_nombre} ha sido enviado o está listo para recojo.',
                    enlace='/perfil',
                )
            elif nuevo_estado == Pedido.Estado.ENTREGADO:
                _crear_notificacion(
                    usuario=comprador_usuario,
                    tipo='PEDIDO_ENTREGADO',
                    titulo='¡Pedido entregado!',
                    mensaje=f'Tu pedido #{pedido.numero_pedido} ha sido entregado exitosamente. ¡Gracias por tu compra!',
                    enlace='/perfil',
                )
            elif nuevo_estado == Pedido.Estado.CANCELADO:
                _crear_notificacion(
                    usuario=comprador_usuario,
                    tipo='PEDIDO_CANCELADO',
                    titulo='Pedido cancelado',
                    mensaje=f'Tu pedido #{pedido.numero_pedido} de {empresa_nombre} fue cancelado.',
                    enlace='/perfil',
                )

    if nuevo_estado_pago:
        if nuevo_estado_pago not in OrdenCompra.EstadoPago.values:
            raise ValueError('Estado de pago inválido.')
        estado_pago_ant = pedido.orden_compra.estado_pago
        pedido.orden_compra.estado_pago = nuevo_estado_pago
        pedido.orden_compra.save(update_fields=['estado_pago'])
        if nuevo_estado_pago == OrdenCompra.EstadoPago.PAGADO:
            pedido.orden_compra.pagos.filter(estado=Pago.Estado.PENDIENTE).update(
                estado=Pago.Estado.APROBADO, fecha_pago=timezone.now()
            )
            if pedido.estado == Pedido.Estado.PENDIENTE:
                pedido.estado = Pedido.Estado.CONFIRMADO
                pedido.save(update_fields=['estado'])

            if estado_pago_ant != OrdenCompra.EstadoPago.PAGADO and comprador_usuario:
                _crear_notificacion(
                    usuario=comprador_usuario,
                    tipo='PAGO_CONFIRMADO',
                    titulo='¡Pago confirmado!',
                    mensaje=f'El pago de tu pedido #{pedido.numero_pedido} fue verificado y confirmado por {empresa_nombre}.',
                    enlace='/perfil',
                )
        elif nuevo_estado_pago == OrdenCompra.EstadoPago.FALLIDO:
            pedido.orden_compra.pagos.filter(estado=Pago.Estado.PENDIENTE).update(
                estado=Pago.Estado.RECHAZADO
            )
            if estado_pago_ant != OrdenCompra.EstadoPago.FALLIDO and comprador_usuario:
                _crear_notificacion(
                    usuario=comprador_usuario,
                    tipo='PAGO_RECHAZADO',
                    titulo='Comprobante de pago rechazado',
                    mensaje=f'El comprobante del pedido #{pedido.numero_pedido} no pudo ser verificado por {empresa_nombre}.',
                    enlace='/perfil',
                )


class ListaPedidosAdminView(generics.ListAPIView):
    """CU12: el SuperAdmin/Admin ve los pedidos/ventas de TODAS las
    empresas — ?empresa=<id> para filtrar a una en particular, ?tipo=
    pedido|venta para el dashboard correspondiente."""

    permission_classes = [EsAdmin]
    serializer_class = PedidoSerializer
    pagination_class = PedidoPagination

    def get_queryset(self):
        qs = _filtrar_pedidos(_pedidos_queryset(), self.request.query_params)
        empresa_id = self.request.query_params.get('empresa')
        if empresa_id:
            qs = qs.filter(empresa_id=empresa_id)
        return qs


def _bloquear_pedido(pedido):
    orden = OrdenCompra.objects.select_for_update().get(pk=pedido.orden_compra_id)
    pedido = get_object_or_404(Pedido.objects.select_for_update(), pk=pedido.pk, orden_compra=orden)
    pedido.orden_compra = orden
    return pedido


def _eliminar_pedido(pedido):
    pedido = _bloquear_pedido(pedido)
    if hasattr(pedido, 'devolucion'):
        raise ValidationError('Este pedido tiene un reclamo y debe conservarse en el historial.')
    if pedido.orden_compra.pedidos.filter(devolucion__isnull=False).exists():
        raise ValidationError('Esta compra tiene un reclamo y debe conservar su historial.')
    pedido.delete()


class EditarEliminarPedidoAdminView(APIView):
    """CU12: edita (estado del pedido y/o estado de pago) o elimina
    cualquier pedido/venta."""

    permission_classes = [EsAdmin]

    @transaction.atomic
    def patch(self, request, pedido_id):
        pedido = _bloquear_pedido(get_object_or_404(Pedido, id=pedido_id))
        try:
            _aplicar_cambios_pedido(request, pedido)
        except ValueError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        _log(request, 'EDITAR_PEDIDO', pedido.id, {'numero_pedido': pedido.numero_pedido, 'estado': pedido.estado})
        return Response(PedidoSerializer(pedido).data)

    @transaction.atomic
    def delete(self, request, pedido_id):
        pedido = get_object_or_404(Pedido, id=pedido_id)
        numero = pedido.numero_pedido
        _eliminar_pedido(pedido)
        _log(request, 'ELIMINAR_PEDIDO', pedido_id, {'numero_pedido': numero})
        return Response(status=status.HTTP_204_NO_CONTENT)


class ListaMisPedidosView(generics.ListAPIView):
    """CU12: la empresa (dueño o empleado con permiso 'gestionar_pedidos')
    ve SUS PROPIOS pedidos/ventas."""

    permission_classes = [TienePermisoEmpleado]
    permiso_requerido = 'gestionar_pedidos'
    serializer_class = PedidoSerializer
    pagination_class = PedidoPagination

    def get_queryset(self):
        qs = _pedidos_queryset().filter(empresa=self.request.user.get_empresa())
        return _filtrar_pedidos(qs, self.request.query_params)


class EditarEliminarMiPedidoView(APIView):
    """CU12: la empresa edita o elimina uno de SUS pedidos/ventas —
    get_object_or_404 filtra por su propia empresa."""

    permission_classes = [TienePermisoEmpleado]
    permiso_requerido = 'gestionar_pedidos'

    @transaction.atomic
    def patch(self, request, pedido_id):
        pedido = _bloquear_pedido(get_object_or_404(
            Pedido.objects.select_related('orden_compra'), id=pedido_id, empresa=request.user.get_empresa()
        ))
        try:
            _aplicar_cambios_pedido(request, pedido)
        except ValueError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        _log(request, 'EDITAR_PEDIDO', pedido.id, {'numero_pedido': pedido.numero_pedido, 'estado': pedido.estado})
        return Response(PedidoSerializer(pedido).data)

    @transaction.atomic
    def delete(self, request, pedido_id):
        pedido = get_object_or_404(Pedido, id=pedido_id, empresa=request.user.get_empresa())
        numero = pedido.numero_pedido
        _eliminar_pedido(pedido)
        _log(request, 'ELIMINAR_PEDIDO', pedido_id, {'numero_pedido': numero})
        return Response(status=status.HTTP_204_NO_CONTENT)


def _entregas_queryset():
    return Entrega.objects.select_related(
        'pedido__empresa', 'pedido__direccion_envio', 'pedido__sucursal_recojo',
        'pedido__orden_compra__comprador__usuario',
    ).order_by('-id')


@transaction.atomic
def _marcar_entregada(entrega):
    pedido = _bloquear_pedido(entrega.pedido)
    if pedido.estado == Pedido.Estado.DEVUELTO:
        raise ValidationError('Este pedido ya fue devuelto.')
    with connection.cursor() as cursor:
        cursor.execute('SELECT fn_marcar_entregada(%s)', [entrega.pedido_id])
    entrega.refresh_from_db()
    if entrega.pedido and entrega.pedido.orden_compra and entrega.pedido.orden_compra.comprador:
        comprador_usuario = entrega.pedido.orden_compra.comprador.usuario
        _crear_notificacion(
            usuario=comprador_usuario,
            tipo='PEDIDO_ENTREGADO',
            titulo='¡Pedido entregado!',
            mensaje=f'Tu entrega del pedido #{entrega.pedido.numero_pedido} fue completada.',
            enlace='/perfil',
        )


class ListaEntregasAdminView(generics.ListAPIView):
    """CU13: el SuperAdmin/Admin ve las entregas de TODAS las empresas —
    solo de pedidos ya pagados (una Entrega nace junto con su Pedido, pero
    solo importa el envío una vez que el pago está confirmado)."""

    permission_classes = [EsAdmin]
    serializer_class = EntregaSerializer
    pagination_class = PedidoPagination

    def get_queryset(self):
        qs = _entregas_queryset().filter(pedido__orden_compra__estado_pago__in=ORDEN_PAGADA)
        empresa_id = self.request.query_params.get('empresa')
        if empresa_id:
            qs = qs.filter(pedido__empresa_id=empresa_id)
        estado = self.request.query_params.get('estado')
        if estado:
            qs = qs.filter(estado=estado)
        return qs


class EditarEliminarEntregaAdminView(APIView):
    """CU13: edita (estado/fecha) o elimina la entrega de cualquier pedido."""

    permission_classes = [EsAdmin]

    def patch(self, request, entrega_id):
        entrega = get_object_or_404(Entrega, id=entrega_id)
        serializer = EntregaSerializer(entrega, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        _log(request, 'EDITAR_ENTREGA', entrega.id, {'numero_pedido': entrega.pedido.numero_pedido, 'estado': entrega.estado}, entidad_afectada='entrega')
        return Response(EntregaSerializer(entrega).data)

    def delete(self, request, entrega_id):
        entrega = get_object_or_404(Entrega, id=entrega_id)
        numero = entrega.pedido.numero_pedido
        entrega.delete()
        _log(request, 'ELIMINAR_ENTREGA', entrega_id, {'numero_pedido': numero}, entidad_afectada='entrega')
        return Response(status=status.HTTP_204_NO_CONTENT)


class MarcarEntregadaAdminView(APIView):
    """CU13: atajo que marca la entrega ENTREGADA y, en la misma
    transacción (vía fn_marcar_entregada), el pedido como ENTREGADO —
    disparando la comisión de venta automática (CU26)."""

    permission_classes = [EsAdmin]

    def post(self, request, entrega_id):
        entrega = get_object_or_404(Entrega, id=entrega_id)
        _marcar_entregada(entrega)
        _log(request, 'MARCAR_ENTREGADA', entrega.id, {'numero_pedido': entrega.pedido.numero_pedido}, entidad_afectada='entrega')
        return Response(EntregaSerializer(entrega).data)


class ListaMisEntregasView(generics.ListAPIView):
    """CU13: la empresa (dueño o empleado con permiso 'gestionar_pedidos')
    ve las entregas de SUS PROPIOS pedidos pagados."""

    permission_classes = [TienePermisoEmpleado]
    permiso_requerido = 'gestionar_pedidos'
    serializer_class = EntregaSerializer
    pagination_class = PedidoPagination

    def get_queryset(self):
        qs = _entregas_queryset().filter(
            pedido__empresa=self.request.user.get_empresa(),
            pedido__orden_compra__estado_pago__in=ORDEN_PAGADA,
        )
        estado = self.request.query_params.get('estado')
        if estado:
            qs = qs.filter(estado=estado)
        return qs


class EditarEliminarMiEntregaView(APIView):
    """CU13: la empresa edita o elimina la entrega de uno de SUS pedidos."""

    permission_classes = [TienePermisoEmpleado]
    permiso_requerido = 'gestionar_pedidos'

    def patch(self, request, entrega_id):
        entrega = get_object_or_404(Entrega, id=entrega_id, pedido__empresa=request.user.get_empresa())
        serializer = EntregaSerializer(entrega, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        _log(request, 'EDITAR_ENTREGA', entrega.id, {'numero_pedido': entrega.pedido.numero_pedido, 'estado': entrega.estado}, entidad_afectada='entrega')
        return Response(EntregaSerializer(entrega).data)

    def delete(self, request, entrega_id):
        entrega = get_object_or_404(Entrega, id=entrega_id, pedido__empresa=request.user.get_empresa())
        numero = entrega.pedido.numero_pedido
        entrega.delete()
        _log(request, 'ELIMINAR_ENTREGA', entrega_id, {'numero_pedido': numero}, entidad_afectada='entrega')
        return Response(status=status.HTTP_204_NO_CONTENT)


class MarcarMiEntregaEntregadaView(APIView):
    """CU13: la empresa marca la entrega de uno de SUS pedidos como
    ENTREGADA (ver MarcarEntregadaAdminView)."""

    permission_classes = [TienePermisoEmpleado]
    permiso_requerido = 'gestionar_pedidos'

    def post(self, request, entrega_id):
        entrega = get_object_or_404(Entrega, id=entrega_id, pedido__empresa=request.user.get_empresa())
        _marcar_entregada(entrega)
        _log(request, 'MARCAR_ENTREGADA', entrega.id, {'numero_pedido': entrega.pedido.numero_pedido}, entidad_afectada='entrega')
        return Response(EntregaSerializer(entrega).data)


class ListaMisComprasView(generics.ListAPIView):
    """CU26: el comprador ve (y desde el frontend puede imprimir/exportar)
    sus propios recibos de compra pagada — solo lectura, no puede editar
    ni eliminar (eso es exclusivo de SuperAdmin/empresa, ver CU12)."""

    permission_classes = [EsComprador]
    serializer_class = PedidoSerializer
    pagination_class = PedidoPagination

    def get_queryset(self):
        return _pedidos_queryset().filter(
            orden_compra__comprador__usuario=self.request.user,
        ).filter(
            Q(
                orden_compra__estado_pago__in=ORDEN_PAGADA,
                estado__in=[
                    Pedido.Estado.CONFIRMADO,
                    Pedido.Estado.EN_PREPARACION,
                    Pedido.Estado.ENVIADO,
                    Pedido.Estado.ENTREGADO,
                ],
            ) | Q(estado=Pedido.Estado.DEVUELTO) |
            Q(
                orden_compra__metodo_pago=OrdenCompra.MetodoPago.QR,
                orden_compra__estado_pago=OrdenCompra.EstadoPago.PENDIENTE,
                estado=Pedido.Estado.PENDIENTE,
            )
        )


def _numero_pedido():
    with connection.cursor() as cursor:
        cursor.execute('SELECT fn_generar_numero_pedido()')
        return cursor.fetchone()[0]


def _stock_disponible(producto_id):
    return InventarioSucursal.objects.filter(producto_id=producto_id).aggregate(
        total=Sum('cantidad_disponible')
    )['total'] or 0


class IniciarCheckoutView(APIView):
    """CU12/CU26: crea la orden de compra real a partir del carrito
    (dividida en un Pedido por empresa, como ya documentaba
    OrdenCompra.__doc__). Soporta pago por QR (con comprobante adjunto)
    o pasarela de pago PayPal."""

    permission_classes = [EsComprador]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def post(self, request):
        items = request.data.get('items')
        if isinstance(items, str):
            try:
                items = json.loads(items)
            except Exception:
                items = []
        items = items or []

        entregas = request.data.get('entregas')
        if isinstance(entregas, str):
            try:
                entregas = json.loads(entregas)
            except Exception:
                entregas = {}
        entregas = entregas or {}

        payment_token_id = request.data.get('payment_token_id')
        plataforma = request.data.get('plataforma')
        metodo_pago = (request.data.get('metodo_pago') or 'PAYPAL').upper()
        comprobante = request.FILES.get('comprobante')

        if not items:
            return Response({'detail': 'El carrito está vacío.'}, status=status.HTTP_400_BAD_REQUEST)

        comprador = get_object_or_404(Comprador, usuario=request.user)
        producto_ids = [it['producto_id'] for it in items if it.get('producto_id') and not it.get('combo_id')]
        combo_ids = [it['combo_id'] for it in items if it.get('combo_id')]
        productos = {p.id: p for p in Producto.objects.select_related('empresa').filter(id__in=producto_ids)}
        combos = {c.id: c for c in Combo.objects.select_related('empresa').filter(id__in=combo_ids, activo=True, estado=Combo.Estado.ACTIVA)}

        por_empresa = {}
        requerido_por_producto = {}

        for it in items:
            cantidad = int(it.get('cantidad', 0))
            if cantidad <= 0:
                return Response({'detail': 'Hay una cantidad inválida en el carrito.'}, status=status.HTTP_400_BAD_REQUEST)

            if it.get('combo_id'):
                combo = combos.get(it['combo_id'])
                if not combo:
                    return Response({'detail': 'Uno de los combos del carrito ya no está disponible.'}, status=status.HTTP_400_BAD_REQUEST)
                try:
                    info_combo = validar_y_calcular_seleccion_combo(combo, it.get('seleccion') or [], multiplicador=cantidad)
                except ValueError as exc:
                    return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

                for det in info_combo['seleccion']:
                    pid = det['producto_id']
                    requerido_por_producto[pid] = requerido_por_producto.get(pid, 0) + (det['cantidad'] * cantidad)

                grupo = por_empresa.setdefault(combo.empresa_id, {'empresa': combo.empresa, 'items': []})
                grupo['items'].append({
                    'tipo': 'combo',
                    'combo': combo,
                    'seleccion': info_combo['seleccion'],
                    'cantidad': cantidad,
                    'precio_unitario': combo.precio_fijo,
                })
                continue

            producto = productos.get(it.get('producto_id'))
            if not producto:
                return Response({'detail': 'Hay un producto inválido en el carrito.'}, status=status.HTTP_400_BAD_REQUEST)
            requerido_por_producto[producto.id] = requerido_por_producto.get(producto.id, 0) + cantidad
            precio_unitario = producto.precio_descuento if producto.precio_descuento else producto.precio
            grupo = por_empresa.setdefault(producto.empresa_id, {'empresa': producto.empresa, 'items': []})
            grupo['items'].append({
                'tipo': 'producto',
                'producto': producto,
                'cantidad': cantidad,
                'precio_unitario': precio_unitario,
            })

        # Validación de stock acumulado considerando productos sueltos + productos dentro de combos
        for pid, req_total in requerido_por_producto.items():
            if req_total > _stock_disponible(pid):
                nombre_p = Producto.objects.filter(pk=pid).values_list('nombre', flat=True).first() or f'#{pid}'
                return Response({'detail': f'"{nombre_p}" no tiene suficiente stock para completar tu pedido.'}, status=status.HTTP_400_BAD_REQUEST)

        monto_total = sum(
            it['cantidad'] * it['precio_unitario']
            for grupo in por_empresa.values() for it in grupo['items']
        )

        metodo_orden = (
            OrdenCompra.MetodoPago.QR if metodo_pago == 'QR'
            else OrdenCompra.MetodoPago.PAYPAL
        )

        try:
            with transaction.atomic():
                orden = OrdenCompra.objects.create(
                    comprador=comprador,
                    monto_total=monto_total,
                    metodo_pago=metodo_orden,
                    estado_pago=OrdenCompra.EstadoPago.PENDIENTE,
                    comprobante=comprobante,
                )

                # CU11: Marca el carrito abierto del comprador como CONVERTIDO
                Carrito.objects.filter(comprador=comprador, estado=Carrito.Estado.ABIERTO).update(estado=Carrito.Estado.CONVERTIDO)

                for empresa_id, grupo in por_empresa.items():
                    entrega_cfg = entregas.get(str(empresa_id)) or {}
                    modalidad = entrega_cfg.get('modalidad')
                    sucursal = None
                    direccion = None
                    if modalidad == Pedido.ModalidadEntrega.RECOJO_TIENDA:
                        sucursal = get_object_or_404(Sucursal, id=entrega_cfg.get('sucursal_id'), empresa_id=empresa_id)
                    elif modalidad == Pedido.ModalidadEntrega.ENVIO_DOMICILIO:
                        direccion = get_object_or_404(Direccion, id=entrega_cfg.get('direccion_id'), comprador=comprador)
                    else:
                        raise ValueError(f'Falta indicar cómo se entrega el pedido de {grupo["empresa"].razon_social}.')

                    subtotal = sum(it['cantidad'] * it['precio_unitario'] for it in grupo['items'])
                    pedido = Pedido.objects.create(
                        orden_compra=orden, empresa_id=empresa_id, numero_pedido=_numero_pedido(),
                        subtotal=subtotal, modalidad_entrega=modalidad,
                        sucursal_recojo=sucursal, direccion_envio=direccion,
                    )
                    Entrega.objects.create(pedido=pedido, estado=Entrega.Estado.PENDIENTE)
                    for it in sorted(
                        grupo['items'],
                        key=lambda item: (0, item['producto'].pk) if item['tipo'] == 'producto' else (1, item['combo'].pk),
                    ):
                        if it['tipo'] == 'combo':
                            combo = it['combo']
                            det_texto = ', '.join(f'{s["nombre"]} x{s["cantidad"]}' for s in it['seleccion'])
                            pi = PedidoItem.objects.create(
                                pedido=pedido,
                                combo=combo,
                                descripcion_combo=det_texto[:500],
                                cantidad=it['cantidad'],
                                precio_unitario=it['precio_unitario'],
                                subtotal=it['cantidad'] * it['precio_unitario'],
                            )
                            detalles_crear = []
                            for s in sorted(it['seleccion'], key=lambda x: x['producto_id']):
                                qty_real = s['cantidad'] * it['cantidad']
                                suc_id = descontar_stock(
                                    s['producto_id'], qty_real, sucursal.pk if sucursal else None,
                                )
                                if suc_id is None:
                                    raise ValueError(f'"{s["nombre"]}" ya no tiene suficiente stock para el combo.')
                                detalles_crear.append(PedidoItemComboDetalle(
                                    pedido_item=pi,
                                    producto_id=s['producto_id'],
                                    sucursal_stock_id=suc_id,
                                    cantidad=qty_real,
                                ))
                            PedidoItemComboDetalle.objects.bulk_create(detalles_crear)
                        else:
                            sucursal_stock_id = descontar_stock(
                                it['producto'].pk, it['cantidad'], sucursal.pk if sucursal else None,
                            )
                            if sucursal_stock_id is None:
                                raise ValueError(f'"{it["producto"].nombre}" ya no tiene suficiente stock.')
                            PedidoItem.objects.create(
                                pedido=pedido, producto=it['producto'], cantidad=it['cantidad'],
                                precio_unitario=it['precio_unitario'], subtotal=it['cantidad'] * it['precio_unitario'],
                                sucursal_stock_id=sucursal_stock_id,
                            )

                if metodo_orden == OrdenCompra.MetodoPago.QR:
                    Pago.objects.create(
                        orden_compra=orden,
                        monto=monto_total,
                        metodo=Pago.Metodo.QR,
                        estado=Pago.Estado.PENDIENTE,
                        fecha_pago=timezone.now(),
                    )
        except ValueError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        # Si el comprador eligió QR con comprobante, se completa el pedido sin ir a PayPal
        if metodo_orden == OrdenCompra.MetodoPago.QR:
            numeros = list(orden.pedidos.values_list('numero_pedido', flat=True))
            _crear_notificacion(
                usuario=request.user,
                tipo='PAGO_QR_PENDIENTE',
                titulo='Comprobante QR recibido',
                mensaje=f'Tu comprobante para los pedidos {", ".join(numeros)} fue recibido. La tienda verificará el pago en breve.',
                enlace='/perfil',
            )
            for ped in orden.pedidos.select_related('empresa__usuario_dueno').all():
                if ped.empresa and ped.empresa.usuario_dueno:
                    _crear_notificacion(
                        usuario=ped.empresa.usuario_dueno,
                        tipo='NUEVO_PEDIDO_QR',
                        titulo='Nuevo comprobante QR por verificar',
                        mensaje=f'El comprador {comprador.usuario.nombre or comprador.usuario.email} envió un comprobante para el pedido #{ped.numero_pedido}.',
                        enlace='/empresa/pedidos',
                    )
            _log(request, 'INICIAR_CHECKOUT_QR', orden.id, {'monto_total': str(monto_total)}, entidad_afectada='orden_compra')
            return Response({
                'orden_compra_id': orden.id,
                'numeros_pedido': numeros,
                'metodo': 'QR',
                'requiere_popup_paypal': False,
                'mensaje': 'Pedido registrado con éxito. El vendedor verificará tu comprobante de pago.',
            }, status=status.HTTP_201_CREATED)

        # Flujo PayPal:
        monto_usd = (monto_total / settings.TASA_CAMBIO_USD_BOB).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        referencia = paypal_client.referencia_checkout(orden.pk)
        try:
            if plataforma == 'movil':
                paypal_orden = paypal_client.crear_orden(
                    monto_usd, payment_token_id,
                    return_url='vecinomarket://pago-exitoso',
                    cancel_url='vecinomarket://pago-cancelado',
                    referencia=referencia,
                )
            else:
                paypal_orden = paypal_client.crear_orden(monto_usd, payment_token_id, referencia=referencia)
        except (PaypalError, RequestException):
            with transaction.atomic():
                _restituir_stock_orden(orden)
                orden.estado_pago = OrdenCompra.EstadoPago.FALLIDO
                orden.save(update_fields=['estado_pago'])
            return Response({'detail': 'No se pudo abrir el pago de PayPal.'}, status=status.HTTP_502_BAD_GATEWAY)

        orden.paypal_orden_id = paypal_orden['id']
        orden.save(update_fields=['paypal_orden_id'])
        _log(request, 'INICIAR_CHECKOUT', orden.id, {'monto_total': str(monto_total), 'monto_usd': str(monto_usd)}, entidad_afectada='orden_compra')
        enlace_aprobacion = next(
            (l['href'] for l in paypal_orden.get('links', []) if l.get('rel') == 'approve'), None
        )
        return Response({
            'orden_compra_id': orden.id,
            'paypal_order_id': paypal_orden['id'],
            'requiere_popup_paypal': payment_token_id is None,
            'monto_usd': str(monto_usd),
            'enlace_aprobacion_paypal': enlace_aprobacion,
        }, status=status.HTTP_201_CREATED)


class ConfirmarPagoCheckoutView(APIView):
    """Segundo paso del checkout: confirma (captura) el pago en PayPal y
    recién ahí marca la orden como PAGADO — antes de esto la orden ya
    existe pero no cuenta como venta real (no aparece en 'Mis compras',
    que filtra por estado_pago=PAGADO). Si el pago falla, restituye el stock."""

    permission_classes = [EsComprador]

    @transaction.atomic
    def post(self, request, orden_compra_id):
        orden = get_object_or_404(
            OrdenCompra.objects.select_for_update(of=('self',)),
            id=orden_compra_id, comprador__usuario=request.user,
            estado_pago=OrdenCompra.EstadoPago.PENDIENTE, metodo_pago=OrdenCompra.MetodoPago.PAYPAL,
        )
        paypal_order_id = request.data.get('paypal_order_id')
        if not paypal_order_id:
            return Response({'detail': 'Falta paypal_order_id.'}, status=status.HTTP_400_BAD_REQUEST)
        if orden.paypal_orden_id != paypal_order_id:
            return Response(
                {'detail': 'La orden de PayPal no coincide. Inicia el pago de nuevo.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            resultado = paypal_client.capturar_orden(
                paypal_order_id, idempotency_key=paypal_client.referencia_checkout(orden.pk)[:36],
            )
        except RequestException:
            return Response(
                {'detail': 'PayPal no respondió. Vuelve a consultar el mismo pago.'},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        except PaypalError as exc:
            if exc.detalle.get('name') in {'INTERNAL_SERVER_ERROR', 'SERVICE_UNAVAILABLE'}:
                return Response(
                    {'detail': 'PayPal no confirmó el pago. Vuelve a consultar el mismo pago.'},
                    status=status.HTTP_502_BAD_GATEWAY,
                )
            with transaction.atomic():
                orden.estado_pago = OrdenCompra.EstadoPago.FALLIDO
                orden.save(update_fields=['estado_pago'])
                _restituir_stock_orden(orden)
                Pago.objects.create(
                    orden_compra=orden, monto=orden.monto_total, metodo=Pago.Metodo.PAYPAL,
                    referencia_pasarela=paypal_order_id, estado=Pago.Estado.RECHAZADO,
                )
            return Response({'detail': str(exc), 'paypal': exc.detalle}, status=status.HTTP_502_BAD_GATEWAY)

        captura = paypal_client.captura_completada(resultado)
        if captura is None and resultado.get('status') in {'COMPLETED', 'PENDING', 'APPROVED'}:
            return Response(
                {'detail': 'La captura aún no está confirmada. Vuelve a consultar el mismo pago.'},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        aprobado = captura is not None

        with transaction.atomic():
            if aprobado:
                orden.estado_pago = OrdenCompra.EstadoPago.PAGADO
                orden.pedidos.update(estado=Pedido.Estado.CONFIRMADO)
            else:
                orden.estado_pago = OrdenCompra.EstadoPago.FALLIDO
                _restituir_stock_orden(orden)
            orden.save(update_fields=['estado_pago'])
            Pago.objects.create(
                orden_compra=orden, monto=orden.monto_total, metodo=Pago.Metodo.PAYPAL,
                referencia_pasarela=paypal_order_id,
                paypal_captura_id=captura['id'] if captura else '',
                paypal_monto_capturado=captura['amount']['value'] if captura else None,
                paypal_moneda=captura['amount']['currency_code'] if captura else '',
                estado=Pago.Estado.APROBADO if aprobado else Pago.Estado.RECHAZADO,
                fecha_pago=timezone.now() if aprobado else None,
            )

        _log(request, 'CONFIRMAR_PAGO', orden.id, {'aprobado': aprobado, 'paypal_order_id': paypal_order_id}, entidad_afectada='orden_compra')
        if not aprobado:
            _crear_notificacion(
                usuario=request.user,
                tipo='PAGO_RECHAZADO',
                titulo='Pago no completado',
                mensaje='El pago con PayPal no pudo ser procesado o fue rechazado.',
                enlace='/perfil',
            )
            return Response({'detail': 'PayPal no aprobó el pago.'}, status=status.HTTP_402_PAYMENT_REQUIRED)

        numeros = list(orden.pedidos.values_list('numero_pedido', flat=True))
        _crear_notificacion(
            usuario=request.user,
            tipo='PAGO_CONFIRMADO',
            titulo='¡Pago confirmado!',
            mensaje=f'Tu pago fue aprobado exitosamente. Pedidos confirmados: {", ".join(numeros)}.',
            enlace='/perfil',
        )
        for ped in orden.pedidos.select_related('empresa__usuario_dueno').all():
            if ped.empresa and ped.empresa.usuario_dueno:
                _crear_notificacion(
                    usuario=ped.empresa.usuario_dueno,
                    tipo='NUEVA_VENTA',
                    titulo='Nueva venta confirmada',
                    mensaje=f'El pedido #{ped.numero_pedido} fue pagado y confirmado con éxito.',
                    enlace='/empresa/pedidos',
                )

        return Response({
            'aprobado': True,
            'orden_compra_id': orden.id,
            'numeros_pedido': numeros,
        })
