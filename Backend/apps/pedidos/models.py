import uuid

from django.db import models

from apps.core.models import BaseModel


class Carrito(BaseModel):
    class Estado(models.TextChoices):
        ABIERTO = 'ABIERTO', 'Abierto'
        CONVERTIDO = 'CONVERTIDO', 'Convertido'
        ABANDONADO = 'ABANDONADO', 'Abandonado'

    comprador = models.ForeignKey('usuarios.Comprador', on_delete=models.CASCADE, related_name='carritos')
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.ABIERTO)

    class Meta:
        verbose_name = 'Carrito'
        verbose_name_plural = 'Carritos'

    def __str__(self):
        return f'Carrito #{self.id} - {self.comprador}'


class CarritoItem(models.Model):
    carrito = models.ForeignKey(Carrito, on_delete=models.CASCADE, related_name='items')
    producto = models.ForeignKey('catalogo.Producto', on_delete=models.CASCADE, related_name='+', null=True, blank=True)
    combo = models.ForeignKey('promociones.Combo', on_delete=models.CASCADE, related_name='+', null=True, blank=True)
    seleccion_combo = models.JSONField(default=list, blank=True)
    cantidad = models.PositiveIntegerField()
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        verbose_name = 'Ítem de carrito'
        verbose_name_plural = 'Ítems de carrito'
        constraints = [
            models.CheckConstraint(check=models.Q(cantidad__gt=0), name='carrito_item_cantidad_gt_0'),
        ]

    @property
    def nombre_display(self):
        if self.combo_id:
            return self.combo.nombre
        return self.producto.nombre if self.producto_id else 'Artículo'

    def __str__(self):
        return f'{self.nombre_display} x{self.cantidad}'


class OrdenCompra(BaseModel):
    """Una orden agrupa el checkout; se divide en un pedido por cada empresa involucrada."""

    class MetodoPago(models.TextChoices):
        TARJETA = 'TARJETA', 'Tarjeta'
        QR = 'QR', 'QR'
        PAYPAL = 'PAYPAL', 'PayPal'
        PASARELA = 'PASARELA', 'Pasarela'

    class EstadoPago(models.TextChoices):
        PENDIENTE = 'PENDIENTE', 'Pendiente'
        PAGADO = 'PAGADO', 'Pagado'
        FALLIDO = 'FALLIDO', 'Fallido'
        REEMBOLSO_PARCIAL = 'REEMBOLSO_PARCIAL', 'Reembolso parcial'
        REEMBOLSADO = 'REEMBOLSADO', 'Reembolsado'

    comprador = models.ForeignKey('usuarios.Comprador', on_delete=models.CASCADE, related_name='ordenes')
    monto_total = models.DecimalField(max_digits=10, decimal_places=2)
    metodo_pago = models.CharField(max_length=20, choices=MetodoPago.choices)
    paypal_orden_id = models.CharField(max_length=100, blank=True)
    estado_pago = models.CharField(max_length=20, choices=EstadoPago.choices, default=EstadoPago.PENDIENTE)
    comprobante = models.ImageField(upload_to='comprobantes_pago/', null=True, blank=True)

    @property
    def comprobante_url(self):
        return self.comprobante.url if self.comprobante else ''

    class Meta:
        verbose_name = 'Orden de compra'
        verbose_name_plural = 'Órdenes de compra'
        constraints = [
            models.CheckConstraint(check=models.Q(monto_total__gte=0), name='orden_monto_total_gte_0'),
        ]

    def __str__(self):
        return f'Orden #{self.id} - {self.comprador}'


class Pago(models.Model):
    class Metodo(models.TextChoices):
        TARJETA = 'TARJETA', 'Tarjeta'
        QR = 'QR', 'QR'
        PAYPAL = 'PAYPAL', 'PayPal'
        PASARELA = 'PASARELA', 'Pasarela'

    class Estado(models.TextChoices):
        PENDIENTE = 'PENDIENTE', 'Pendiente'
        APROBADO = 'APROBADO', 'Aprobado'
        RECHAZADO = 'RECHAZADO', 'Rechazado'
        REEMBOLSO_PARCIAL = 'REEMBOLSO_PARCIAL', 'Reembolso parcial'
        REEMBOLSADO = 'REEMBOLSADO', 'Reembolsado'

    orden_compra = models.ForeignKey(OrdenCompra, on_delete=models.CASCADE, related_name='pagos')
    monto = models.DecimalField(max_digits=10, decimal_places=2)
    metodo = models.CharField(max_length=20, choices=Metodo.choices)
    referencia_pasarela = models.CharField(max_length=100, blank=True)
    paypal_captura_id = models.CharField(max_length=100, blank=True)
    paypal_monto_capturado = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    paypal_moneda = models.CharField(max_length=3, blank=True)
    comprobante = models.ImageField(upload_to='comprobantes_pago/', null=True, blank=True)
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.PENDIENTE)
    fecha_pago = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'Pago'
        verbose_name_plural = 'Pagos'
        constraints = [
            models.CheckConstraint(check=models.Q(monto__gte=0), name='pago_monto_gte_0'),
        ]

    def __str__(self):
        return f'Pago #{self.id} - {self.estado}'


class Pedido(BaseModel):
    class Estado(models.TextChoices):
        PENDIENTE = 'PENDIENTE', 'Pendiente'
        CONFIRMADO = 'CONFIRMADO', 'Confirmado'
        EN_PREPARACION = 'EN_PREPARACION', 'En preparación'
        ENVIADO = 'ENVIADO', 'Enviado'
        ENTREGADO = 'ENTREGADO', 'Entregado'
        CANCELADO = 'CANCELADO', 'Cancelado'
        DEVUELTO = 'DEVUELTO', 'Devuelto'

    class ModalidadEntrega(models.TextChoices):
        RECOJO_TIENDA = 'RECOJO_TIENDA', 'Recojo en tienda'
        ENVIO_DOMICILIO = 'ENVIO_DOMICILIO', 'Envío a domicilio'

    orden_compra = models.ForeignKey(OrdenCompra, on_delete=models.CASCADE, related_name='pedidos')
    empresa = models.ForeignKey('usuarios.Empresa', on_delete=models.CASCADE, related_name='pedidos')
    numero_pedido = models.CharField(max_length=30, unique=True)
    subtotal = models.DecimalField(max_digits=10, decimal_places=2)
    comision_monto = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.PENDIENTE)
    modalidad_entrega = models.CharField(max_length=20, choices=ModalidadEntrega.choices)
    sucursal_recojo = models.ForeignKey(
        'inventario.Sucursal', on_delete=models.SET_NULL, null=True, blank=True, related_name='pedidos_recojo'
    )
    direccion_envio = models.ForeignKey(
        'usuarios.Direccion', on_delete=models.SET_NULL, null=True, blank=True, related_name='pedidos_envio'
    )

    class Meta:
        verbose_name = 'Pedido'
        verbose_name_plural = 'Pedidos'
        indexes = [
            models.Index(fields=['empresa']),
            models.Index(fields=['orden_compra']),
        ]
        constraints = [
            models.CheckConstraint(check=models.Q(subtotal__gte=0), name='pedido_subtotal_gte_0'),
            models.CheckConstraint(
                check=(
                    models.Q(modalidad_entrega='RECOJO_TIENDA', sucursal_recojo__isnull=False)
                    | models.Q(modalidad_entrega='ENVIO_DOMICILIO', direccion_envio__isnull=False)
                ),
                name='pedido_modalidad_entrega_consistente',
            ),
        ]

    def __str__(self):
        return self.numero_pedido


class PedidoItem(models.Model):
    pedido = models.ForeignKey(Pedido, on_delete=models.CASCADE, related_name='items')
    producto = models.ForeignKey('catalogo.Producto', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    combo = models.ForeignKey('promociones.Combo', on_delete=models.PROTECT, related_name='+', null=True, blank=True)
    descripcion_combo = models.CharField(max_length=500, blank=True)
    sucursal_stock = models.ForeignKey(
        'inventario.Sucursal', on_delete=models.PROTECT, related_name='+', null=True, blank=True,
    )
    cantidad = models.PositiveIntegerField()
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)
    subtotal = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        verbose_name = 'Ítem de pedido'
        verbose_name_plural = 'Ítems de pedido'
        constraints = [
            models.CheckConstraint(check=models.Q(cantidad__gt=0), name='pedido_item_cantidad_gt_0'),
        ]

    @property
    def nombre_display(self):
        if self.combo_id:
            return self.combo.nombre
        return self.producto.nombre if self.producto_id else 'Artículo'

    def __str__(self):
        return f'{self.nombre_display} x{self.cantidad}'


class PedidoItemComboDetalle(models.Model):
    """CU31: Desglose de los productos reales elegidos dentro de un Combo
    para trazabilidad de stock, entregas y devoluciones."""

    pedido_item = models.ForeignKey(PedidoItem, on_delete=models.CASCADE, related_name='combo_detalles')
    producto = models.ForeignKey('catalogo.Producto', on_delete=models.PROTECT, related_name='+')
    sucursal_stock = models.ForeignKey(
        'inventario.Sucursal', on_delete=models.PROTECT, related_name='+', null=True, blank=True,
    )
    cantidad = models.PositiveIntegerField()

    class Meta:
        verbose_name = 'Detalle de combo en pedido'
        verbose_name_plural = 'Detalles de combos en pedidos'
        constraints = [
            models.CheckConstraint(check=models.Q(cantidad__gt=0), name='pedido_combo_det_cantidad_gt_0'),
        ]

    def __str__(self):
        return f'{self.producto.nombre} x{self.cantidad}'


class Entrega(models.Model):
    class Estado(models.TextChoices):
        PENDIENTE = 'PENDIENTE', 'Pendiente'
        EN_CAMINO = 'EN_CAMINO', 'En camino'
        ENTREGADA = 'ENTREGADA', 'Entregada'
        CANCELADA = 'CANCELADA', 'Cancelada'

    pedido = models.OneToOneField(Pedido, on_delete=models.CASCADE, related_name='entrega')
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.PENDIENTE)
    fecha_estimada = models.DateField(null=True, blank=True)
    fecha_entregada = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'Entrega'
        verbose_name_plural = 'Entregas'

    def __str__(self):
        return f'Entrega pedido {self.pedido.numero_pedido} - {self.estado}'


class SolicitudDevolucion(BaseModel):
    class Motivo(models.TextChoices):
        DANADO = 'DANADO', 'Producto dañado'
        NO_CORRESPONDE = 'NO_CORRESPONDE', 'El producto no corresponde'
        INCOMPLETO = 'INCOMPLETO', 'Pedido incompleto'

    class Estado(models.TextChoices):
        PENDIENTE = 'PENDIENTE', 'En revisión'
        RECHAZADA = 'RECHAZADA', 'Rechazada por la empresa'
        EN_MEDIACION = 'EN_MEDIACION', 'En mediación'
        RECHAZADA_MEDIACION = 'RECHAZADA_MEDIACION', 'Rechazo confirmado'
        REEMBOLSO_PENDIENTE = 'REEMBOLSO_PENDIENTE', 'Reembolso pendiente'
        APROBADA = 'APROBADA', 'Reembolsada'

    pedido = models.OneToOneField(Pedido, on_delete=models.PROTECT, related_name='devolucion')
    comprador = models.ForeignKey('usuarios.Comprador', on_delete=models.PROTECT, related_name='devoluciones')
    motivo = models.CharField(max_length=20, choices=Motivo.choices)
    descripcion = models.TextField(max_length=2000)
    evidencia = models.ImageField(upload_to='devoluciones/evidencias/')
    estado = models.CharField(max_length=24, choices=Estado.choices, default=Estado.PENDIENTE)
    respuesta = models.TextField(max_length=2000, blank=True)
    motivo_mediacion = models.TextField(max_length=2000, blank=True)
    resolucion_mediacion = models.TextField(max_length=2000, blank=True)
    fecha_respuesta = models.DateTimeField(null=True, blank=True)
    fecha_mediacion = models.DateTimeField(null=True, blank=True)
    fecha_resolucion = models.DateTimeField(null=True, blank=True)
    fecha_reembolso = models.DateTimeField(null=True, blank=True)
    fecha_intento_paypal = models.DateTimeField(null=True, blank=True)
    pago = models.ForeignKey(Pago, on_delete=models.PROTECT, related_name='devoluciones', null=True, blank=True)
    referencia_reembolso = models.CharField(max_length=100, blank=True)
    monto_reembolso = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    monto_pasarela = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    sucursales_restitucion = models.JSONField(default=dict, blank=True)
    clave_reembolso = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)

    class Meta:
        ordering = ('-creado_en', '-id')
        indexes = [models.Index(fields=['estado', '-creado_en'], name='pedidos_devol_estado_fecha')]

    def __str__(self):
        return f'Devolución de {self.pedido}'


class ListaDeseoItem(BaseModel):
    """
    CU30: Gestionar Lista de Deseos y Alertas de Precio.
    El comprador guarda productos de su interés (transversal a múltiples empresas)
    y configura alertas para cuando el precio baje.
    """
    comprador = models.ForeignKey(
        'usuarios.Comprador',
        on_delete=models.CASCADE,
        related_name='lista_deseos'
    )
    producto = models.ForeignKey(
        'catalogo.Producto',
        on_delete=models.CASCADE,
        related_name='deseado_por'
    )
    precio_al_guardar = models.DecimalField(max_digits=10, decimal_places=2)
    notificar_baja_precio = models.BooleanField(default=True)
    precio_objetivo = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text='Precio meta deseado por el cliente para recibir alerta'
    )
    ultima_alerta_enviada = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'Ítem de Lista de Deseos'
        verbose_name_plural = 'Ítems de Lista de Deseos'
        unique_together = ('comprador', 'producto')
        ordering = ('-creado_en',)

    def __str__(self):
        return f'{self.comprador.usuario.email} - {self.producto.nombre}'

