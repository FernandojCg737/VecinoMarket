from decimal import Decimal
from io import BytesIO

from django.contrib.gis.geos import Point
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image
from rest_framework.test import APIClient

from apps.catalogo.models import Categoria, HistorialPrecioProducto, Producto
from apps.inventario.models import InventarioSucursal, Sucursal
from apps.pedidos.models import OrdenCompra, Pedido, PedidoItemComboDetalle
from apps.promociones.models import Combo
from apps.usuarios.models import Comprador, Empresa, Usuario


@override_settings(SECURE_SSL_REDIRECT=False)
class CU31YCU32Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cat = Categoria.objects.create(nombre='Panadería')

        cls.u_emp1 = Usuario.objects.create_user(email='emp1-cu31@test.com', nombre='Panadería A', rol='EMPRESA')
        cls.emp1 = Empresa.objects.create(
            usuario_dueno=cls.u_emp1,
            razon_social='Panadería El Barrio',
            nit='111111',
            slug='panaderia-el-barrio-test',
            ciudad='Santa Cruz',
            ubicacion=Point(-63.180, -17.780, srid=4326),
        )
        cls.suc1 = Sucursal.objects.create(
            empresa=cls.emp1,
            nombre='Central',
            ubicacion=Point(-63.181, -17.781, srid=4326),
        )

        cls.u_emp2 = Usuario.objects.create_user(email='emp2-cu32@test.com', nombre='Tienda B', rol='EMPRESA')
        cls.emp2 = Empresa.objects.create(
            usuario_dueno=cls.u_emp2,
            razon_social='Micromercado Vecino',
            nit='222222',
            slug='micromercado-vecino-test',
            ciudad='Santa Cruz',
            ubicacion=Point(-63.195, -17.795, srid=4326),
        )
        cls.suc2 = Sucursal.objects.create(
            empresa=cls.emp2,
            nombre='Norte',
            ubicacion=Point(-63.195, -17.795, srid=4326),
        )

        cls.p1 = Producto.objects.create(empresa=cls.emp1, categoria=cls.cat, nombre='Pan Sarnita', precio=Decimal('2.00'))
        cls.p2 = Producto.objects.create(empresa=cls.emp1, categoria=cls.cat, nombre='Pan Marraqueta', precio=Decimal('2.50'))
        cls.p3 = Producto.objects.create(empresa=cls.emp1, categoria=cls.cat, nombre='Leche Entera', precio=Decimal('7.00'))

        cls.p2_b = Producto.objects.create(empresa=cls.emp2, categoria=cls.cat, nombre='Pan Sarnita Especial', precio=Decimal('3.00'))
        cls.p3_b = Producto.objects.create(empresa=cls.emp2, categoria=cls.cat, nombre='Leche Descremada', precio=Decimal('6.00'))

        InventarioSucursal.objects.create(producto=cls.p1, sucursal=cls.suc1, cantidad_disponible=20)
        InventarioSucursal.objects.create(producto=cls.p2, sucursal=cls.suc1, cantidad_disponible=15)
        InventarioSucursal.objects.create(producto=cls.p3, sucursal=cls.suc1, cantidad_disponible=10)
        InventarioSucursal.objects.create(producto=cls.p2_b, sucursal=cls.suc2, cantidad_disponible=10)
        InventarioSucursal.objects.create(producto=cls.p3_b, sucursal=cls.suc2, cantidad_disponible=10)

        cls.u_comp = Usuario.objects.create_user(email='comp-cu31@test.com', nombre='Juan', rol='COMPRADOR')
        cls.comprador = Comprador.objects.create(usuario=cls.u_comp)

    def test_cu31_armar_combo_y_descuento_stock_checkout(self):
        client_emp = APIClient()
        client_emp.force_authenticate(user=self.u_emp1)

        # 1. Crear combo de 3 unidades por Bs 5.00
        res = client_emp.post('/api/promociones/mis-combos/', {
            'nombre': 'Combo 3 Panes',
            'precio_fijo': '5.00',
            'cantidad_requerida': 3,
            'productos': [self.p1.id, self.p2.id],
        }, format='json')
        self.assertEqual(res.status_code, 201)
        combo_id = res.data['id']

        # 2. Validar selección inválida (solo 2 de 3) -> 400
        client_comp = APIClient()
        client_comp.force_authenticate(user=self.u_comp)
        res_bad = client_comp.post(f'/api/promociones/combos/{combo_id}/validar-seleccion/', {
            'seleccion': [{'producto_id': self.p1.id, 'cantidad': 2}],
        }, format='json')
        self.assertEqual(res_bad.status_code, 400)

        # 3. Validar selección correcta (2 Pan Sarnita + 1 Pan Marraqueta = Bs 6.50 -> Combo Bs 5.00, ahorro Bs 1.50)
        res_ok = client_comp.post(f'/api/promociones/combos/{combo_id}/validar-seleccion/', {
            'seleccion': [
                {'producto_id': self.p1.id, 'cantidad': 2},
                {'producto_id': self.p2.id, 'cantidad': 1},
            ],
        }, format='json')
        self.assertEqual(res_ok.status_code, 200)
        self.assertEqual(res_ok.data['ahorro_bs'], 1.5)

        # 4. Checkout QR con el combo -> descuenta stock real (20->18 y 15->14)
        img_io = BytesIO()
        Image.new('RGB', (10, 10)).save(img_io, format='PNG')
        comprobante = SimpleUploadedFile('comp.png', img_io.getvalue(), content_type='image/png')

        res_ck = client_comp.post('/api/pedidos/checkout/', {
            'items': '[{"combo_id": %d, "cantidad": 1, "seleccion": [{"producto_id": %d, "cantidad": 2}, {"producto_id": %d, "cantidad": 1}]}]' % (combo_id, self.p1.id, self.p2.id),
            'entregas': '{"%d": {"modalidad": "RECOJO_TIENDA", "sucursal_id": %d}}' % (self.emp1.id, self.suc1.id),
            'metodo_pago': 'QR',
            'comprobante': comprobante,
        }, format='multipart')
        self.assertEqual(res_ck.status_code, 201, res_ck.data)

        inv1 = InventarioSucursal.objects.get(producto=self.p1, sucursal=self.suc1)
        inv2 = InventarioSucursal.objects.get(producto=self.p2, sucursal=self.suc1)
        self.assertEqual(inv1.cantidad_disponible, 18)
        self.assertEqual(inv2.cantidad_disponible, 14)
        self.assertEqual(PedidoItemComboDetalle.objects.count(), 2)

        # 5. Sincronizar carrito con combo y consultar mis-compras sin errores
        res_cart = client_comp.post('/api/pedidos/mi-carrito/', {
            'items': [{'combo_id': combo_id, 'cantidad': 1, 'seleccion': [{'producto_id': self.p1.id, 'cantidad': 2}, {'producto_id': self.p2.id, 'cantidad': 1}]}],
        }, format='json')
        self.assertEqual(res_cart.status_code, 200)
        res_cart_get = client_comp.get('/api/pedidos/mi-carrito/')
        self.assertEqual(res_cart_get.status_code, 200)
        self.assertEqual(res_cart_get.data['items'][0]['tipo'], 'combo')

        res_compras = client_comp.get('/api/pedidos/mis-compras/')
        self.assertEqual(res_compras.status_code, 200)
        self.assertEqual(len(res_compras.data['results'][0]['items'][0]['combo_detalles']), 2)

    def test_cu32_comparador_historial_y_canasta_barrio(self):
        # Crear un producto cuyo nombre contiene 'Pan' como subcadena ('Pantalones')
        p_trampa = Producto.objects.create(
            empresa=self.emp2, categoria=self.cat, nombre='Pantalones Jeans', precio=Decimal('150.00')
        )
        InventarioSucursal.objects.create(producto=p_trampa, sucursal=self.suc2, cantidad_disponible=5)

        # Cambio de precio dispara señal HistorialPrecioProducto
        self.p1.precio = Decimal('1.80')
        self.p1.save()
        self.assertGreaterEqual(HistorialPrecioProducto.objects.filter(producto=self.p1).count(), 2)

        client = APIClient()
        # Buscar 'Pan' NO debe incluir 'Pantalones Jeans'
        res_pan = client.get('/api/catalogo/comparar/', {'q': 'Pan'})
        self.assertEqual(res_pan.status_code, 200)
        nombres_pan = [r['nombre'] for r in res_pan.data['resultados']]
        self.assertNotIn('Pantalones Jeans', nombres_pan)
        self.assertIn('Pan Sarnita', nombres_pan)

        res_comp = client.get('/api/catalogo/comparar/', {
            'q': 'Pan Sarnita',
            'lat': '-17.780',
            'lon': '-63.180',
            'precio_max': '5',
        })
        self.assertEqual(res_comp.status_code, 200)
        self.assertEqual(res_comp.data['resumen']['total_resultados'], 2)
        self.assertTrue(res_comp.data['resultados'][0]['es_mas_barato'])
        self.assertIsNotNone(res_comp.data['resultados'][0]['distancia_km'])

        # Canasta del Barrio: 5 panes + 2 leches
        # Emp1: 5 * 1.80 + 2 * 7.00 = 23.00
        # Emp2: 5 * 3.00 + 2 * 6.00 = 27.00
        # Mixta: 5 * 1.80 + 2 * 6.00 = 21.00
        res_can = client.post('/api/catalogo/canasta-barrio/', {
            'items': [
                {'termino': 'Pan Sarnita', 'cantidad': 5},
                {'termino': 'Leche', 'cantidad': 2},
            ],
            'lat': -17.780,
            'lon': -63.180,
        }, format='json')
        self.assertEqual(res_can.status_code, 200)
        self.assertEqual(res_can.data['tiendas'][0]['empresa_id'], self.emp1.id)
        self.assertEqual(res_can.data['tiendas'][0]['total_bs'], 23.0)
        self.assertEqual(res_can.data['compra_mixta_optima']['total_bs'], 21.0)
