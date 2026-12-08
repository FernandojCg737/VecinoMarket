from rest_framework import serializers

from .models import Carrito, CarritoItem, Entrega, Pedido, PedidoItem


class CarritoItemSerializer(serializers.ModelSerializer):
    producto_nombre = serializers.SerializerMethodField()
    empresa_nombre = serializers.SerializerMethodField()
    subtotal = serializers.SerializerMethodField()

    class Meta:
        model = CarritoItem
        fields = ['id', 'producto', 'combo', 'seleccion_combo', 'producto_nombre', 'empresa_nombre', 'cantidad', 'precio_unitario', 'subtotal']

    def get_producto_nombre(self, obj):
        if obj.combo_id:
            detalles = ', '.join(f'{d.get("nombre", "")} x{d.get("cantidad", 1)}' for d in (obj.seleccion_combo or []))
            return f'Combo: {obj.combo.nombre}' + (f' ({detalles})' if detalles else '')
        return obj.producto.nombre if obj.producto_id else 'Artículo'

    def get_empresa_nombre(self, obj):
        if obj.combo_id and obj.combo.empresa:
            return obj.combo.empresa.razon_social
        if obj.producto_id and obj.producto.empresa:
            return obj.producto.empresa.razon_social
        return ''

    def get_subtotal(self, obj):
        return obj.cantidad * obj.precio_unitario


class CarritoDetalleAdminSerializer(serializers.ModelSerializer):
    """CU11: detalle de un carrito — el SuperAdmin/Admin solo puede VER, no
    hay create/update/delete acá (el único que modifica su carrito es el
    propio comprador, desde su sesión de compra)."""

    comprador_nombre = serializers.SerializerMethodField()
    comprador_email = serializers.CharField(source='comprador.usuario.email', read_only=True)
    items = CarritoItemSerializer(many=True, read_only=True)

    class Meta:
        model = Carrito
        fields = ['id', 'comprador', 'comprador_nombre', 'comprador_email', 'estado', 'items', 'creado_en', 'actualizado_en']

    def get_comprador_nombre(self, obj):
        u = obj.comprador.usuario
        return f"{u.nombre} {u.apellido}".strip() if (u.nombre or u.apellido) else u.email


class PedidoItemSerializer(serializers.ModelSerializer):
    producto_nombre = serializers.SerializerMethodField()
    combo_detalles = serializers.SerializerMethodField()

    class Meta:
        model = PedidoItem
        fields = [
            'id', 'producto', 'combo', 'descripcion_combo', 'combo_detalles',
            'producto_nombre', 'cantidad', 'precio_unitario', 'subtotal',
        ]

    def get_producto_nombre(self, obj):
        if obj.combo_id:
            return f'Combo: {obj.combo.nombre}' + (f' ({obj.descripcion_combo})' if obj.descripcion_combo else '')
        return obj.producto.nombre if obj.producto_id else 'Artículo'

    def get_combo_detalles(self, obj):
        if not obj.combo_id:
            return []
        return [
            {'producto_id': d.producto_id, 'nombre': d.producto.nombre, 'cantidad': d.cantidad}
            for d in obj.combo_detalles.select_related('producto').all()
        ]


class PedidoSerializer(serializers.ModelSerializer):
    """CU12: un Pedido es "Venta" o "Pedido" según orden_compra.estado_pago
    — no es un campo propio del modelo, así que va aparte como read-only
    (la vista es la que escribe estado/estado_pago, ver views.py). Se
    reutiliza tal cual tanto para el admin (cualquier empresa) como para
    la autogestión de la empresa (queryset ya viene filtrado a la suya)."""

    empresa_nombre = serializers.CharField(source='empresa.razon_social', read_only=True)
    comprador_nombre = serializers.SerializerMethodField()
    comprador_email = serializers.CharField(source='orden_compra.comprador.usuario.email', read_only=True)
    metodo_pago = serializers.CharField(source='orden_compra.metodo_pago', read_only=True)
    estado_pago = serializers.CharField(source='orden_compra.estado_pago', read_only=True)
    fecha = serializers.DateTimeField(source='creado_en', read_only=True)
    items = PedidoItemSerializer(many=True, read_only=True)
    comprobante_url = serializers.SerializerMethodField()
    reclamo_id = serializers.IntegerField(source='devolucion.pk', read_only=True, default=None)

    class Meta:
        model = Pedido
        fields = [
            'id', 'numero_pedido', 'empresa', 'empresa_nombre', 'comprador_nombre', 'comprador_email',
            'subtotal', 'comision_monto', 'estado', 'modalidad_entrega',
            'metodo_pago', 'estado_pago', 'fecha', 'items', 'comprobante_url', 'reclamo_id',
        ]

    def get_comprador_nombre(self, obj):
        u = obj.orden_compra.comprador.usuario
        return f"{u.nombre} {u.apellido}".strip()

    def get_comprobante_url(self, obj):
        url = obj.orden_compra.comprobante_url
        if not url:
            return ''
        if url.startswith(('http://', 'https://')):
            return url
        request = self.context.get('request')
        path = url if url.startswith('/') else f'/{url}'
        if request:
            return request.build_absolute_uri(path)
        from django.conf import settings
        backend_host = getattr(settings, 'RENDER_EXTERNAL_HOSTNAME', '')
        if backend_host:
            return f'https://{backend_host}{path}'
        return path


class EntregaSerializer(serializers.ModelSerializer):
    """CU13: el envío de un pedido pagado — a qué dirección (puesta por el
    comprador, geolocalizada) o a qué sucursal de recojo, y en qué estado
    va. 'pedido' es de solo lectura (una Entrega nace ligada 1 a 1 a su
    Pedido, no se reasigna)."""

    numero_pedido = serializers.CharField(source='pedido.numero_pedido', read_only=True)
    empresa_nombre = serializers.CharField(source='pedido.empresa.razon_social', read_only=True)
    comprador_nombre = serializers.CharField(source='pedido.orden_compra.comprador.usuario.nombre', read_only=True)
    modalidad_entrega = serializers.CharField(source='pedido.modalidad_entrega', read_only=True)
    destino = serializers.SerializerMethodField()

    class Meta:
        model = Entrega
        fields = [
            'id', 'pedido', 'numero_pedido', 'empresa_nombre', 'comprador_nombre',
            'modalidad_entrega', 'destino', 'estado', 'fecha_estimada', 'fecha_entregada',
        ]
        extra_kwargs = {'pedido': {'read_only': True}}

    def get_destino(self, obj):
        pedido = obj.pedido
        if pedido.modalidad_entrega == Pedido.ModalidadEntrega.ENVIO_DOMICILIO:
            d = pedido.direccion_envio
            return d.direccion_texto if d else '—'
        return pedido.sucursal_recojo.nombre if pedido.sucursal_recojo else '—'
