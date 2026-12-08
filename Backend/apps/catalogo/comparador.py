import re
from datetime import timedelta
from decimal import Decimal

from django.contrib.gis.geos import Point
from django.db import connection
from django.db.models import Avg, Count, Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.inventario.models import InventarioSucursal, Sucursal
from apps.reportes.models import Valoracion
from apps.usuarios.models import Direccion, Empresa

from .models import HistorialPrecioProducto, Producto


def _punto_comprador(request):
    """Obtiene coordenadas (lat, lon) desde query/body o desde la dirección
    predeterminada del comprador autenticado."""
    lat_raw = request.query_params.get('lat') if request.method == 'GET' else request.data.get('lat')
    lon_raw = request.query_params.get('lon') if request.method == 'GET' else request.data.get('lon')
    if lat_raw not in (None, '') and lon_raw not in (None, ''):
        try:
            return Point(float(lon_raw), float(lat_raw), srid=4326)
        except (TypeError, ValueError):
            pass

    user = getattr(request, 'user', None)
    if user and user.is_authenticated and hasattr(user, 'comprador'):
        dir_pred = (
            Direccion.objects.filter(comprador=user.comprador, activo=True)
            .order_by('-es_predeterminada', '-id')
            .first()
        )
        if dir_pred and dir_pred.ubicacion:
            return dir_pred.ubicacion
        if user.comprador.ubicacion_default:
            return user.comprador.ubicacion_default
    return None


def _distancias_empresas_km(punto):
    """Calcula la distancia mínima en km desde `punto` hacia cada empresa usando
    PostGIS ST_Distance sobre sucursal activa (preferido) o empresa.ubicacion."""
    if punto is None:
        return {}
    wkt = f'SRID=4326;POINT({punto.x} {punto.y})'
    distancias = {}
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT s.empresa_id,
                   MIN(ST_Distance(s.ubicacion, ST_GeogFromText(%s)) / 1000.0) AS km
            FROM inventario_sucursal s
            WHERE s.activo = true AND s.estado = 'ACTIVA' AND s.ubicacion IS NOT NULL
            GROUP BY s.empresa_id
            """,
            [wkt],
        )
        for emp_id, km in cursor.fetchall():
            if km is not None:
                distancias[emp_id] = round(float(km), 2)

        cursor.execute(
            """
            SELECT e.id,
                   ST_Distance(e.ubicacion, ST_GeogFromText(%s)) / 1000.0 AS km
            FROM usuarios_empresa e
            WHERE e.estado = 'ACTIVA' AND e.ubicacion IS NOT NULL
            """,
            [wkt],
        )
        for emp_id, km in cursor.fetchall():
            if km is not None and emp_id not in distancias:
                distancias[emp_id] = round(float(km), 2)
    return distancias


def _reputacion_empresas():
    rows = (
        Valoracion.objects.filter(activo=True)
        .values('empresa_id')
        .annotate(promedio=Avg('calificacion'), total=Count('id'))
    )
    return {
        r['empresa_id']: {
            'promedio': round(float(r['promedio'] or 0), 2),
            'total': int(r['total'] or 0),
        }
        for r in rows
    }


def _resolver_imagen(producto, request):
    first_img = producto.imagenes.first()
    if not first_img:
        return ''
    url = first_img.url_efectiva
    if request and url and url.startswith('/'):
        return request.build_absolute_uri(url)
    return url


_VOCAL_REGEX = {
    'a': '[aáàä]', 'á': '[aáàä]',
    'e': '[eéèë]', 'é': '[eéèë]',
    'i': '[iíìï]', 'í': '[iíìï]',
    'o': '[oóòö]', 'ó': '[oóòö]',
    'u': '[uúùü]', 'ú': '[uúùü]', 'ü': '[uúùü]',
}


def _patron_palabra_acento_insensible(palabra):
    return ''.join(_VOCAL_REGEX.get(ch.lower(), re.escape(ch)) for ch in palabra)


def _buscar_productos_termino(qs_base, termino):
    """Busca productos por palabras evitando falsos positivos por subcadenas
    (ej. que 'Pan' no devuelva 'Pantalones'). Prioriza coincidencia de palabra
    completa/plural (\m...\M), luego prefijo de palabra (\m...), y solo como
    último recurso icontains."""
    palabras = [w.strip() for w in termino.split() if len(w.strip()) >= 2]
    if not palabras:
        palabras = [termino.strip()]
    palabras = [w for w in palabras if w]
    if not palabras:
        return qs_base

    # 1. Palabra completa (acepta plural simple -s/-es y tildes opcionales)
    q_exacta = Q()
    for p in palabras:
        pat = _patron_palabra_acento_insensible(p)
        q_exacta &= Q(nombre__iregex=rf'\m{pat}(s|es)?\M')
    res_exacta = qs_base.filter(q_exacta)
    if res_exacta.exists():
        return res_exacta

    # 2. Prefijo de palabra (ej. al escribir 'pantal' -> 'Pantalones')
    q_prefijo = Q()
    for p in palabras:
        pat = _patron_palabra_acento_insensible(p)
        q_prefijo &= Q(nombre__iregex=rf'\m{pat}')
    res_prefijo = qs_base.filter(q_prefijo)
    if res_prefijo.exists():
        return res_prefijo

    # 3. Último recurso: coincidencia parcial o por palabra (OR)
    q_and = Q()
    for p in palabras:
        q_and &= Q(nombre__icontains=p)
    coincidencias = qs_base.filter(q_and)
    if coincidencias.exists() or len(palabras) <= 1:
        return coincidencias
    q_or = Q()
    for p in palabras:
        q_or |= Q(nombre__icontains=p)
    return qs_base.filter(q_or)


def _historial_ultimo_mes(producto_ids):
    hace_30d = timezone.now() - timedelta(days=30)
    registros = (
        HistorialPrecioProducto.objects.filter(producto_id__in=producto_ids, registrado_en__gte=hace_30d)
        .order_by('registrado_en', 'id')
    )
    por_prod = {}
    for h in registros:
        por_prod.setdefault(h.producto_id, []).append({
            'fecha': h.registrado_en.isoformat(),
            'precio': float(h.precio_efectivo),
            'motivo': h.motivo,
        })
    return por_prod


class CompararProductosView(APIView):
    """CU32: Pantalla dedicada de comparación de precios lado a lado entre tiendas
    cercanas, con stock, distancia PostGIS, reputación (CU04), filtro por
    presupuesto (<= X Bs.) y variación de precio del último mes."""

    permission_classes = [AllowAny]

    def get(self, request):
        q = (request.query_params.get('q') or '').strip()
        categoria_id = request.query_params.get('categoria')
        precio_max_raw = request.query_params.get('precio_max')
        radio_km_raw = request.query_params.get('radio_km')
        solo_con_stock = (request.query_params.get('solo_con_stock') or '').lower() in ('1', 'true', 'si')
        orden = (request.query_params.get('orden') or 'precio').lower()

        qs = (
            Producto.objects.filter(
                activo=True, estado=Producto.Estado.ACTIVO, empresa__estado='ACTIVA'
            )
            .select_related('empresa', 'categoria')
            .prefetch_related('imagenes')
            .annotate(stock_total=Coalesce(Sum('inventarios__cantidad_disponible'), 0))
        )
        if q:
            qs = _buscar_productos_termino(qs, q)
        if categoria_id:
            qs = qs.filter(categoria_id=categoria_id)
        if solo_con_stock:
            qs = qs.filter(stock_total__gt=0)

        productos = list(qs[:80])

        precio_max = None
        if precio_max_raw not in (None, ''):
            try:
                precio_max = Decimal(str(precio_max_raw))
            except Exception:
                precio_max = None

        radio_km = None
        if radio_km_raw not in (None, ''):
            try:
                radio_km = float(radio_km_raw)
            except ValueError:
                radio_km = None

        punto = _punto_comprador(request)
        distancias = _distancias_empresas_km(punto)
        reputaciones = _reputacion_empresas()
        historiales = _historial_ultimo_mes([p.id for p in productos])

        # Sucursal principal / con stock por producto
        sucursales_prod = {}
        for inv in (
            InventarioSucursal.objects.filter(producto_id__in=[p.id for p in productos], sucursal__activo=True)
            .select_related('sucursal')
        ):
            sucursales_prod.setdefault(inv.producto_id, []).append({
                'sucursal_id': inv.sucursal_id,
                'nombre': inv.sucursal.nombre,
                'stock': inv.cantidad_disponible,
            })

        items = []
        for p in productos:
            precio_actual = p.precio_descuento if p.precio_descuento is not None else p.precio
            if precio_max is not None and precio_actual > precio_max:
                continue

            dist_km = distancias.get(p.empresa_id)
            if radio_km is not None and dist_km is not None and dist_km > radio_km:
                continue

            hist = historiales.get(p.id, [])
            if not hist:
                hist = [{'fecha': p.actualizado_en.isoformat(), 'precio': float(precio_actual), 'motivo': 'Precio vigente'}]

            precio_inicial_30d = hist[0]['precio']
            precio_min_30d = min(h['precio'] for h in hist)
            precio_max_30d = max(h['precio'] for h in hist)
            variacion_30d_pct = (
                round(((float(precio_actual) - precio_inicial_30d) / precio_inicial_30d) * 100, 1)
                if precio_inicial_30d > 0
                else 0.0
            )

            rep = reputaciones.get(p.empresa_id, {'promedio': 0.0, 'total': 0})
            items.append({
                'producto_id': p.id,
                'nombre': p.nombre,
                'categoria': p.categoria.nombre if p.categoria else '',
                'imagen': _resolver_imagen(p, request),
                'empresa_id': p.empresa_id,
                'empresa_nombre': p.empresa.razon_social,
                'empresa_logo': p.empresa.logo_url,
                'empresa_ciudad': p.empresa.ciudad,
                'precio_actual': float(precio_actual),
                'precio_normal': float(p.precio),
                'tiene_descuento': p.precio_descuento is not None,
                'stock': int(p.stock_total or 0),
                'sucursales': sucursales_prod.get(p.id, []),
                'distancia_km': dist_km,
                'reputacion_promedio': rep['promedio'],
                'total_valoraciones': rep['total'],
                'historial_30d': hist,
                'variacion_30d_pct': variacion_30d_pct,
                'precio_min_30d': precio_min_30d,
                'precio_max_30d': precio_max_30d,
                'es_mas_barato': False,
                'es_mas_cercano': False,
                'mejor_reputacion': False,
            })

        if items:
            min_precio = min(it['precio_actual'] for it in items)
            max_precio = max(it['precio_actual'] for it in items)
            avg_precio = round(sum(it['precio_actual'] for it in items) / len(items), 2)
            con_dist = [it['distancia_km'] for it in items if it['distancia_km'] is not None]
            min_dist = min(con_dist) if con_dist else None
            max_rep = max(it['reputacion_promedio'] for it in items)

            for it in items:
                if it['precio_actual'] == min_precio:
                    it['es_mas_barato'] = True
                if min_dist is not None and it['distancia_km'] == min_dist:
                    it['es_mas_cercano'] = True
                if max_rep > 0 and it['reputacion_promedio'] == max_rep:
                    it['mejor_reputacion'] = True
        else:
            min_precio = max_precio = avg_precio = 0.0

        if orden == 'distancia':
            items.sort(key=lambda x: (x['distancia_km'] is None, x['distancia_km'] or 9999, x['precio_actual']))
        elif orden == 'reputacion':
            items.sort(key=lambda x: (-x['reputacion_promedio'], x['precio_actual']))
        else:
            items.sort(key=lambda x: (x['precio_actual'], x['distancia_km'] is None, x['distancia_km'] or 9999))

        return Response({
            'query': q,
            'tiene_ubicacion': punto is not None,
            'resumen': {
                'total_resultados': len(items),
                'precio_minimo': min_precio,
                'precio_maximo': max_precio,
                'precio_promedio': avg_precio,
                'ahorro_potencial': round(max_precio - min_precio, 2),
            },
            'resultados': items,
        })


class CanastaBarrioView(APIView):
    """CU32: 'Canasta del Barrio' — el comprador arma una lista de productos con
    cantidades (ej. pan x10, leche x2, azúcar x1) y el sistema calcula en qué tienda
    cercana le sale más barata toda la canasta completa, comparando también con la
    combinación más económica entre tiendas."""

    permission_classes = [AllowAny]

    def post(self, request):
        raw_items = request.data.get('items') or []
        if not isinstance(raw_items, list) or not raw_items:
            return Response(
                {'detail': 'Agrega al menos un producto a tu Canasta del Barrio.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        lista_solicitada = []
        for entry in raw_items:
            termino = (entry.get('termino') or entry.get('nombre') or '').strip()
            if not termino:
                continue
            try:
                qty = max(1, int(entry.get('cantidad', 1) or 1))
            except (TypeError, ValueError):
                qty = 1
            lista_solicitada.append({'termino': termino, 'cantidad': qty})

        if not lista_solicitada:
            return Response(
                {'detail': 'Indica al menos un producto válido para cotizar.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        presupuesto_max = None
        if request.data.get('presupuesto_max') not in (None, ''):
            try:
                presupuesto_max = float(request.data.get('presupuesto_max'))
            except (TypeError, ValueError):
                presupuesto_max = None

        punto = _punto_comprador(request)
        distancias = _distancias_empresas_km(punto)
        reputaciones = _reputacion_empresas()

        empresas = {e.id: e for e in Empresa.objects.filter(estado='ACTIVA')}
        productos_activos = (
            Producto.objects.filter(
                activo=True, estado=Producto.Estado.ACTIVO, empresa__estado='ACTIVA'
            )
            .select_related('empresa')
            .prefetch_related('imagenes')
            .annotate(stock_total=Coalesce(Sum('inventarios__cantidad_disponible'), 0))
        )

        # Por cada término solicitado, buscamos todos los candidatos en cualquier tienda
        candidatos_por_termino = {}
        for idx, req_item in enumerate(lista_solicitada):
            coincidentes = list(_buscar_productos_termino(productos_activos, req_item['termino']))
            candidatos_por_termino[idx] = coincidentes

        # Agrupar evaluación por empresa
        tiendas = []
        for emp_id, empresa in empresas.items():
            detalle_items = []
            encontrados = 0
            total_bs = 0.0

            for idx, req_item in enumerate(lista_solicitada):
                qty = req_item['cantidad']
                cands_emp = [p for p in candidatos_por_termino[idx] if p.empresa_id == emp_id]
                con_stock = [p for p in cands_emp if int(p.stock_total or 0) >= qty]
                elegibles = con_stock if con_stock else cands_emp

                if not elegibles:
                    detalle_items.append({
                        'termino': req_item['termino'],
                        'cantidad': qty,
                        'disponible': False,
                        'sin_stock_suficiente': False,
                        'producto_id': None,
                        'producto_nombre': None,
                        'precio_unitario': None,
                        'subtotal': 0.0,
                        'stock': 0,
                        'imagen': '',
                    })
                    continue

                elegido = min(
                    elegibles,
                    key=lambda p: float(p.precio_descuento if p.precio_descuento is not None else p.precio),
                )
                precio_unit = float(
                    elegido.precio_descuento if elegido.precio_descuento is not None else elegido.precio
                )
                stock_disp = int(elegido.stock_total or 0)
                tiene_stock = stock_disp >= qty
                sub = round(precio_unit * qty, 2)
                if tiene_stock:
                    encontrados += 1
                    total_bs += sub

                detalle_items.append({
                    'termino': req_item['termino'],
                    'cantidad': qty,
                    'disponible': tiene_stock,
                    'sin_stock_suficiente': not tiene_stock,
                    'producto_id': elegido.id,
                    'producto_nombre': elegido.nombre,
                    'precio_unitario': precio_unit,
                    'subtotal': sub,
                    'stock': stock_disp,
                    'imagen': _resolver_imagen(elegido, request),
                })

            if any(d['producto_id'] is not None for d in detalle_items):
                rep = reputaciones.get(emp_id, {'promedio': 0.0, 'total': 0})
                canasta_completa = encontrados == len(lista_solicitada)
                total_redondeado = round(total_bs, 2)
                tiendas.append({
                    'empresa_id': emp_id,
                    'empresa_nombre': empresa.razon_social,
                    'empresa_logo': empresa.logo_url,
                    'ciudad': empresa.ciudad,
                    'distancia_km': distancias.get(emp_id),
                    'reputacion_promedio': rep['promedio'],
                    'total_valoraciones': rep['total'],
                    'items_encontrados': encontrados,
                    'items_solicitados': len(lista_solicitada),
                    'canasta_completa': canasta_completa,
                    'total_bs': total_redondeado,
                    'dentro_presupuesto': (
                        True if presupuesto_max is None else total_redondeado <= presupuesto_max
                    ),
                    'es_mejor_opcion': False,
                    'detalle_items': detalle_items,
                })

        # Ordenar: primero canastas completas, luego menor total, luego menor distancia
        tiendas.sort(
            key=lambda t: (
                not t['canasta_completa'],
                -t['items_encontrados'],
                t['total_bs'],
                t['distancia_km'] is None,
                t['distancia_km'] or 9999,
            )
        )

        completas = [t for t in tiendas if t['canasta_completa']]
        if completas:
            completas[0]['es_mejor_opcion'] = True
            max_completa = max(t['total_bs'] for t in completas)
            for t in completas:
                t['ahorro_vs_mas_cara'] = round(max_completa - t['total_bs'], 2)
        elif tiendas:
            tiendas[0]['es_mejor_opcion'] = True

        # Compra mixta óptima (elegir el más barato por cada ítem sin importar tienda)
        mixta_items = []
        mixta_total = 0.0
        for idx, req_item in enumerate(lista_solicitada):
            qty = req_item['cantidad']
            cands = [p for p in candidatos_por_termino[idx] if int(p.stock_total or 0) >= qty]
            if not cands:
                mixta_items.append({
                    'termino': req_item['termino'],
                    'cantidad': qty,
                    'disponible': False,
                })
                continue
            mejor = min(
                cands,
                key=lambda p: float(p.precio_descuento if p.precio_descuento is not None else p.precio),
            )
            precio_unit = float(mejor.precio_descuento if mejor.precio_descuento is not None else mejor.precio)
            sub = round(precio_unit * qty, 2)
            mixta_total += sub
            mixta_items.append({
                'termino': req_item['termino'],
                'cantidad': qty,
                'disponible': True,
                'producto_id': mejor.id,
                'producto_nombre': mejor.nombre,
                'empresa_id': mejor.empresa_id,
                'empresa_nombre': mejor.empresa.razon_social,
                'precio_unitario': precio_unit,
                'subtotal': sub,
                'imagen': _resolver_imagen(mejor, request),
            })

        return Response({
            'tiene_ubicacion': punto is not None,
            'presupuesto_max': presupuesto_max,
            'items_solicitados': lista_solicitada,
            'tiendas': tiendas,
            'compra_mixta_optima': {
                'total_bs': round(mixta_total, 2),
                'items': mixta_items,
            },
        })
