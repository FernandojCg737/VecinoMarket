import 'package:collection/collection.dart';
import 'package:flutter/foundation.dart';
import '../models/producto.dart';

class ItemCarrito {
  ItemCarrito({
    required this.producto,
    this.cantidad = 1,
    String? clave,
    this.comboId,
    this.seleccionCombo = const [],
  }) : clave = clave ?? (comboId != null ? 'combo_$comboId' : 'prod_${producto.id}');

  final String clave;
  final Producto producto;
  final int? comboId;
  final List<Map<String, dynamic>> seleccionCombo;
  int cantidad;

  bool get esCombo => comboId != null;

  String? get detalleCombo {
    if (!esCombo || seleccionCombo.isEmpty) return null;
    return seleccionCombo.map((s) => '${s['nombre']} x${s['cantidad']}').join(', ');
  }

  double get precioUnitario => esCombo
      ? producto.precio
      : (producto.tieneDescuento ? producto.precioDescuento! : producto.precio);

  double get subtotal => precioUnitario * cantidad;

  Map<String, dynamic> toCheckoutJson() {
    if (esCombo) {
      return {
        'combo_id': comboId,
        'seleccion': seleccionCombo,
        'cantidad': cantidad,
      };
    }
    return {
      'producto_id': producto.id,
      'cantidad': cantidad,
    };
  }
}

/// Carrito en memoria por sesión de app con soporte para productos individuales
/// y combos armables (CU31).
class CartService extends ChangeNotifier {
  final List<ItemCarrito> _items = [];
  List<ItemCarrito> get items => List.unmodifiable(_items);

  int get totalItems => _items.fold(0, (acc, it) => acc + it.cantidad);
  double get subtotal => _items.fold(0, (acc, it) => acc + it.subtotal);

  void agregar(Producto producto, {int cantidad = 1}) {
    final clave = 'prod_${producto.id}';
    final existente = _items.where((it) => it.clave == clave).firstOrNull;
    if (existente != null) {
      existente.cantidad += cantidad;
    } else {
      _items.add(ItemCarrito(producto: producto, cantidad: cantidad, clave: clave));
    }
    notifyListeners();
  }

  void agregarCombo({
    required int comboId,
    required String nombre,
    required double precioFijo,
    required int empresaId,
    required String empresaNombre,
    String? imagenUrl,
    required List<Map<String, dynamic>> seleccion,
    int cantidad = 1,
  }) {
    final ordenados = [...seleccion]
      ..sort((a, b) => (a['producto_id'] as int).compareTo(b['producto_id'] as int));
    final firma = ordenados.map((s) => '${s['producto_id']}x${s['cantidad']}').join('_');
    final clave = 'combo_${comboId}_$firma';

    final existente = _items.where((it) => it.clave == clave).firstOrNull;
    if (existente != null) {
      existente.cantidad += cantidad;
    } else {
      final prodVirtual = Producto(
        id: -comboId,
        nombre: nombre,
        descripcion: 'Combo armable',
        precio: precioFijo,
        stock: 999,
        empresaId: empresaId,
        empresaNombre: empresaNombre,
        imagenes: (imagenUrl != null && imagenUrl.isNotEmpty) ? [imagenUrl] : const [],
      );
      _items.add(
        ItemCarrito(
          producto: prodVirtual,
          cantidad: cantidad,
          clave: clave,
          comboId: comboId,
          seleccionCombo: ordenados,
        ),
      );
    }
    notifyListeners();
  }

  void actualizarCantidad(int productoId, int cantidad) {
    actualizarCantidadPorClave('prod_$productoId', cantidad);
  }

  void actualizarCantidadPorClave(String clave, int cantidad) {
    if (cantidad < 1) return;
    final item = _items.where((it) => it.clave == clave).firstOrNull;
    if (item != null) {
      item.cantidad = cantidad;
      notifyListeners();
    }
  }

  void quitar(int productoId) {
    quitarPorClave('prod_$productoId');
  }

  void quitarPorClave(String clave) {
    _items.removeWhere((it) => it.clave == clave);
    notifyListeners();
  }

  void vaciar() {
    _items.clear();
    notifyListeners();
  }
}
