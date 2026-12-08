from decimal import Decimal

from django.db.models import Sum
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from rest_framework import generics, serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.auditoria.models import LogAuditoria
from apps.catalogo.models import Producto
from apps.core.utils import get_client_ip
from apps.inventario.models import InventarioSucursal

from apps.usuarios.permissions import EsAdmin, TienePermisoEmpleado

from .models import Combo


def _log_combo(request, accion, entidad_id, detalle=None):
    LogAuditoria.objects.create(
        usuario=request.user,
        accion=accion,
        entidad_afectada='combo',
        entidad_id=entidad_id,
        detalle=detalle or {},
        ip_origen=get_client_ip(request),
        user_agent=request.META.get('HTTP_USER_AGENT', ''),
    )


def _resolver_imagen_producto(producto, request=None):
    first_img = producto.imagenes.first()
    if not first_img:
        return ''
    url = first_img.url_efectiva
    if request and url and url.startswith('/'):
        return request.build_absolute_uri(url)
    return url


def _stock_producto(producto_id):
    return (
        InventarioSucursal.objects.filter(producto_id=producto_id).aggregate(
            total=Coalesce(Sum('cantidad_disponible'), 0)
        )['total']
        or 0
    )


class _ComboBaseSerializer(serializers.ModelSerializer):
    empresa_nombre = serializers.CharField(source='empresa.razon_social', read_only=True)
    empresa_logo_url = serializers.CharField(source='empresa.logo_url', read_only=True)
    productos = serializers.PrimaryKeyRelatedField(queryset=Producto.objects.all(), many=True)
    productos_detalle = serializers.SerializerMethodField()
    imagen_efectiva = serializers.SerializerMethodField()
    ahorro_estimado = serializers.SerializerMethodField()

    class Meta:
        model = Combo
        fields = [
            'id', 'empresa', 'empresa_nombre', 'empresa_logo_url',
            'nombre', 'descripcion', 'precio_fijo', 'cantidad_requerida',
            'imagen_url', 'imagen_efectiva', 'estado', 'productos',
            'productos_detalle', 'ahorro_estimado', 'creado_en',
        ]
        read_only_fields = ['id', 'empresa_nombre', 'empresa_logo_url', 'imagen_efectiva', 'productos_detalle', 'ahorro_estimado', 'creado_en']

    def get_imagen_efectiva(self, obj):
        if obj.imagen_url:
            return obj.imagen_url
        request = self.context.get('request')
        for prod in obj.productos.all():
            url = _resolver_imagen_producto(prod, request)
            if url:
                return url
        return ''

    def get_productos_detalle(self, obj):
        request = self.context.get('request')
        prods = list(obj.productos.filter(activo=True).prefetch_related('imagenes'))
        stocks = dict(
            InventarioSucursal.objects.filter(producto_id__in=[p.id for p in prods])
            .values('producto_id')
            .annotate(total=Coalesce(Sum('cantidad_disponible'), 0))
            .values_list('producto_id', 'total')
        )
        resultado = []
        for p in prods:
            precio_actual = p.precio_descuento if p.precio_descuento is not None else p.precio
            resultado.append({
                'id': p.id,
                'nombre': p.nombre,
                'precio': float(p.precio),
                'precio_actual': float(precio_actual),
                'estado': p.estado,
                'stock': int(stocks.get(p.id, 0) or 0),
                'imagen': _resolver_imagen_producto(p, request),
            })
        return resultado

    def get_ahorro_estimado(self, obj):
        precios = [
            float(p.precio_descuento if p.precio_descuento is not None else p.precio)
            for p in obj.productos.filter(activo=True)
        ]
        if not precios:
            return 0.0
        promedio_ind = sum(precios) / len(precios)
        referencia = promedio_ind * obj.cantidad_requerida
        return round(max(0.0, referencia - float(obj.precio_fijo)), 2)

    def validate_precio_fijo(self, value):
        if value <= 0:
            raise serializers.ValidationError('El precio fijo del combo debe ser mayor a 0.')
        return value

    def validate_cantidad_requerida(self, value):
        if value < 2:
            raise serializers.ValidationError('Un combo debe requerir al menos 2 unidades.')
        return value

    def validate_productos(self, productos):
        if not productos:
            raise serializers.ValidationError('Selecciona al menos 1 producto permitido para el combo.')
        return productos

    def create(self, validated_data):
        productos = validated_data.pop('productos', [])
        combo = super().create(validated_data)
        combo.productos.set(productos)
        return combo

    def update(self, instance, validated_data):
        productos = validated_data.pop('productos', None)
        combo = super().update(instance, validated_data)
        if productos is not None:
            combo.productos.set(productos)
        return combo


class ComboEmpresaSerializer(_ComboBaseSerializer):
    class Meta(_ComboBaseSerializer.Meta):
        extra_kwargs = {'empresa': {'read_only': True}}

    def validate_productos(self, productos):
        productos = super().validate_productos(productos)
        empresa = self.context['empresa']
        if any(p.empresa_id != empresa.id for p in productos):
            raise serializers.ValidationError('Todos los productos del combo deben pertenecer a tu empresa.')
        return productos


class ComboAdminSerializer(_ComboBaseSerializer):
    class Meta(_ComboBaseSerializer.Meta):
        extra_kwargs = {'empresa': {'read_only': True}}


class ComboPublicoSerializer(_ComboBaseSerializer):
    class Meta(_ComboBaseSerializer.Meta):
        pass


class ListaCombosPublicoView(generics.ListAPIView):
    """CU31: catálogo público de combos armables activos."""

    permission_classes = [AllowAny]
    serializer_class = ComboPublicoSerializer
    pagination_class = None

    def get_queryset(self):
        qs = (
            Combo.objects.filter(
                activo=True, estado=Combo.Estado.ACTIVA, empresa__estado='ACTIVA'
            )
            .select_related('empresa')
            .prefetch_related('productos__imagenes')
            .order_by('-creado_en')
        )
        empresa_id = self.request.query_params.get('empresa')
        if empresa_id:
            qs = qs.filter(empresa_id=empresa_id)
        q = (self.request.query_params.get('q') or '').strip()
        if q:
            qs = qs.filter(nombre__icontains=q) | qs.filter(empresa__razon_social__icontains=q)
        return qs.distinct()


class DetalleComboPublicoView(generics.RetrieveAPIView):
    """CU31: detalle de un combo activo para el armador del comprador."""

    permission_classes = [AllowAny]
    serializer_class = ComboPublicoSerializer

    def get_queryset(self):
        return (
            Combo.objects.filter(activo=True, estado=Combo.Estado.ACTIVA, empresa__estado='ACTIVA')
            .select_related('empresa')
            .prefetch_related('productos__imagenes')
        )


def validar_y_calcular_seleccion_combo(combo, seleccion, multiplicador=1):
    """Valida que la combinación elegida cumpla con el cupo exacto del combo,
    que todos los productos estén permitidos y que exista stock suficiente."""
    if not isinstance(seleccion, list) or not seleccion:
        raise ValueError('Debes elegir los productos de tu combo.')

    permitidos = {
        p.id: p for p in combo.productos.filter(activo=True, estado=Producto.Estado.ACTIVO)
    }

    agrupado = {}
    for entry in seleccion:
        if not isinstance(entry, dict):
            raise ValueError('Formato de selección inválido.')
        try:
            prod_id = int(entry.get('producto_id'))
            qty = int(entry.get('cantidad', 0))
        except (TypeError, ValueError):
            raise ValueError('Producto o cantidad inválida en el combo.')
        if qty <= 0:
            continue
        if prod_id not in permitidos:
            raise ValueError('Uno de los productos elegidos no pertenece a este combo o no está activo.')
        agrupado[prod_id] = agrupado.get(prod_id, 0) + qty

    total_unidades = sum(agrupado.values())
    if total_unidades != combo.cantidad_requerida:
        raise ValueError(
            f'Este combo requiere exactamente {combo.cantidad_requerida} unidades (elegiste {total_unidades}).'
        )

    precio_individual_total = Decimal('0.00')
    detalles = []
    for prod_id, qty in agrupado.items():
        prod = permitidos[prod_id]
        requerido_stock = qty * multiplicador
        disponible = _stock_producto(prod.id)
        if requerido_stock > disponible:
            raise ValueError(
                f'"{prod.nombre}" no tiene stock suficiente (necesitas {requerido_stock}, hay {disponible}).'
            )
        precio_ind = prod.precio_descuento if prod.precio_descuento is not None else prod.precio
        precio_individual_total += precio_ind * qty
        detalles.append({
            'producto_id': prod.id,
            'nombre': prod.nombre,
            'cantidad': qty,
            'precio_unitario': float(precio_ind),
        })

    ahorro_bs = max(Decimal('0.00'), precio_individual_total - combo.precio_fijo)
    ahorro_pct = (
        round(float(ahorro_bs / precio_individual_total * Decimal('100')), 1)
        if precio_individual_total > 0
        else 0.0
    )
    return {
        'valido': True,
        'combo_id': combo.id,
        'nombre': combo.nombre,
        'cantidad_requerida': combo.cantidad_requerida,
        'precio_fijo': float(combo.precio_fijo),
        'precio_individual_total': float(precio_individual_total),
        'ahorro_bs': float(ahorro_bs),
        'ahorro_pct': ahorro_pct,
        'seleccion': detalles,
    }


class ValidarSeleccionComboView(APIView):
    """CU31: valida en tiempo real la combinación elegida y devuelve cuánto ahorra."""

    permission_classes = [AllowAny]

    def post(self, request, pk):
        combo = get_object_or_404(
            Combo, pk=pk, activo=True, estado=Combo.Estado.ACTIVA, empresa__estado='ACTIVA'
        )
        seleccion = request.data.get('seleccion', [])
        multiplicador = int(request.data.get('cantidad_combos', 1) or 1)
        try:
            res = validar_y_calcular_seleccion_combo(combo, seleccion, multiplicador=max(1, multiplicador))
        except ValueError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(res)


class ListaCrearMisCombosView(generics.ListCreateAPIView):
    """CU31: la empresa (o empleado con permiso 'gestionar_promociones') lista y crea sus combos."""

    permission_classes = [TienePermisoEmpleado]
    permiso_requerido = 'gestionar_promociones'
    serializer_class = ComboEmpresaSerializer
    pagination_class = None

    def get_queryset(self):
        return (
            Combo.objects.filter(activo=True, empresa=self.request.user.get_empresa())
            .select_related('empresa')
            .prefetch_related('productos__imagenes')
            .order_by('-creado_en')
        )

    def get_serializer_context(self):
        return {**super().get_serializer_context(), 'empresa': self.request.user.get_empresa()}

    def perform_create(self, serializer):
        combo = serializer.save(empresa=self.request.user.get_empresa())
        _log_combo(self.request, 'CREAR_COMBO', combo.id, {'nombre': combo.nombre})


class EditarEliminarMiComboView(APIView):
    """CU31: editar o eliminar un combo propio de la empresa."""

    permission_classes = [TienePermisoEmpleado]
    permiso_requerido = 'gestionar_promociones'

    def patch(self, request, combo_id):
        empresa = request.user.get_empresa()
        combo = get_object_or_404(Combo, id=combo_id, empresa=empresa)
        serializer = ComboEmpresaSerializer(
            combo, data=request.data, partial=True, context={'request': request, 'empresa': empresa}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        _log_combo(request, 'EDITAR_COMBO', combo.id, {'nombre': combo.nombre})
        return Response(ComboEmpresaSerializer(combo, context={'request': request, 'empresa': empresa}).data)

    def delete(self, request, combo_id):
        empresa = request.user.get_empresa()
        combo = get_object_or_404(Combo, id=combo_id, empresa=empresa)
        nombre = combo.nombre
        combo.activo = False
        combo.estado = Combo.Estado.INACTIVA
        combo.save(update_fields=['activo', 'estado'])
        _log_combo(request, 'DESACTIVAR_COMBO', combo_id, {'nombre': nombre})
        return Response(status=status.HTTP_204_NO_CONTENT)


class ListaCombosAdminView(generics.ListAPIView):
    """CU31: SuperAdmin/Admin supervisa todos los combos de las empresas."""

    permission_classes = [EsAdmin]
    serializer_class = ComboAdminSerializer
    pagination_class = None

    def get_queryset(self):
        qs = (
            Combo.objects.filter(activo=True)
            .select_related('empresa')
            .prefetch_related('productos__imagenes')
            .order_by('-creado_en')
        )
        empresa_id = self.request.query_params.get('empresa')
        if empresa_id:
            qs = qs.filter(empresa_id=empresa_id)
        return qs


class EditarEliminarComboAdminView(APIView):
    """CU31: SuperAdmin/Admin edita o desactiva cualquier combo."""

    permission_classes = [EsAdmin]

    def patch(self, request, combo_id):
        combo = get_object_or_404(Combo, id=combo_id)
        serializer = ComboAdminSerializer(combo, data=request.data, partial=True, context={'request': request})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        _log_combo(request, 'ADMIN_EDITAR_COMBO', combo.id, {'nombre': combo.nombre})
        return Response(ComboAdminSerializer(combo, context={'request': request}).data)

    def delete(self, request, combo_id):
        combo = get_object_or_404(Combo, id=combo_id)
        nombre = combo.nombre
        combo.activo = False
        combo.estado = Combo.Estado.INACTIVA
        combo.save(update_fields=['activo', 'estado'])
        _log_combo(request, 'ADMIN_DESACTIVAR_COMBO', combo_id, {'nombre': nombre})
        return Response(status=status.HTTP_204_NO_CONTENT)
