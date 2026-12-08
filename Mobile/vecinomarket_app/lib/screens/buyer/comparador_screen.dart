import 'package:flutter/material.dart';
import 'package:geolocator/geolocator.dart';
import 'package:provider/provider.dart';
import '../../models/producto.dart';
import '../../services/api_client.dart';
import '../../services/cart_service.dart';
import '../cart_screen.dart';

/// CU32: Comparar Precios y Canasta del Barrio — compara precios de un producto
/// entre tiendas cercanas (stock, distancia PostGIS, reputación e historial de
/// 30 días) o cotiza una lista completa ("Canasta del Barrio").
class ComparadorScreen extends StatefulWidget {
  const ComparadorScreen({super.key, this.initialTab = 0});
  final int initialTab;

  @override
  State<ComparadorScreen> createState() => _ComparadorScreenState();
}

class _ComparadorScreenState extends State<ComparadorScreen> with SingleTickerProviderStateMixin {
  final _api = ApiClient.instance;
  late final TabController _tabController;

  double? _lat;
  double? _lon;
  bool _ubicando = false;

  // Tab 1: Comparar
  final _qCtrl = TextEditingController();
  final _presupuestoCtrl = TextEditingController();
  String _orden = 'precio';
  bool _soloConStock = false;
  bool _cargandoComp = true;
  Map<String, dynamic>? _compData;

  // Tab 2: Canasta del Barrio
  final _terminoCtrl = TextEditingController();
  final _qtyCtrl = TextEditingController(text: '1');
  final _presupuestoCanastaCtrl = TextEditingController();
  final List<Map<String, dynamic>> _canastaItems = [
    {'termino': 'pan', 'cantidad': 5},
    {'termino': 'leche', 'cantidad': 2},
  ];
  bool _cargandoCanasta = false;
  Map<String, dynamic>? _canastaData;

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 2, vsync: this, initialIndex: widget.initialTab);
    _comparar();
    _cotizarCanasta();
  }

  @override
  void dispose() {
    _tabController.dispose();
    _qCtrl.dispose();
    _presupuestoCtrl.dispose();
    _terminoCtrl.dispose();
    _qtyCtrl.dispose();
    _presupuestoCanastaCtrl.dispose();
    super.dispose();
  }

  Future<void> _detectarGPS() async {
    setState(() => _ubicando = true);
    try {
      var perm = await Geolocator.checkPermission();
      if (perm == LocationPermission.denied) {
        perm = await Geolocator.requestPermission();
      }
      if (perm == LocationPermission.always || perm == LocationPermission.whileInUse) {
        final pos = await Geolocator.getCurrentPosition(
          locationSettings: const LocationSettings(accuracy: LocationAccuracy.medium),
        );
        if (mounted) {
          setState(() {
            _lat = pos.latitude;
            _lon = pos.longitude;
          });
          _comparar();
          _cotizarCanasta();
        }
      }
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('No se pudo obtener tu ubicación GPS.')),
        );
      }
    } finally {
      if (mounted) setState(() => _ubicando = false);
    }
  }

  Future<void> _comparar() async {
    setState(() => _cargandoComp = true);
    try {
      final params = <String, dynamic>{'orden': _orden};
      if (_qCtrl.text.trim().isNotEmpty) params['q'] = _qCtrl.text.trim();
      if (_presupuestoCtrl.text.trim().isNotEmpty) params['precio_max'] = _presupuestoCtrl.text.trim();
      if (_soloConStock) params['solo_con_stock'] = 'true';
      if (_lat != null && _lon != null) {
        params['lat'] = _lat;
        params['lon'] = _lon;
      }
      final res = await _api.get('catalogo/comparar/', params: params, autenticado: false);
      if (mounted) {
        setState(() {
          _compData = res as Map<String, dynamic>?;
          _cargandoComp = false;
        });
      }
    } catch (_) {
      if (mounted) setState(() => _cargandoComp = false);
    }
  }

  Future<void> _cotizarCanasta() async {
    if (_canastaItems.isEmpty) return;
    setState(() => _cargandoCanasta = true);
    try {
      final body = <String, dynamic>{'items': _canastaItems};
      if (_presupuestoCanastaCtrl.text.trim().isNotEmpty) {
        body['presupuesto_max'] = _presupuestoCanastaCtrl.text.trim();
      }
      if (_lat != null && _lon != null) {
        body['lat'] = _lat;
        body['lon'] = _lon;
      }
      final res = await _api.post('catalogo/canasta-barrio/', body, autenticado: false);
      if (mounted) {
        setState(() {
          _canastaData = res as Map<String, dynamic>?;
          _cargandoCanasta = false;
        });
      }
    } catch (_) {
      if (mounted) setState(() => _cargandoCanasta = false);
    }
  }

  void _mostrarHistorial(Map<String, dynamic> it) {
    final hist = (it['historial_30d'] as List?) ?? [];
    showModalBottomSheet(
      context: context,
      builder: (ctx) => Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'Historial últimos 30 días: ${it['nombre']}',
              style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 15),
            ),
            const SizedBox(height: 4),
            Text(
              'Mín: Bs ${it['precio_min_30d']} · Máx: Bs ${it['precio_max_30d']} · Variación: ${it['variacion_30d_pct']}%',
              style: TextStyle(fontSize: 12, color: Colors.grey.shade600),
            ),
            const Divider(height: 20),
            ...hist.map((h) {
              final fecha = DateTime.tryParse(h['fecha']?.toString() ?? '');
              final fechaTxt = fecha != null ? '${fecha.day}/${fecha.month}/${fecha.year}' : '';
              return ListTile(
                dense: true,
                contentPadding: EdgeInsets.zero,
                title: Text(h['motivo']?.toString() ?? 'Actualización'),
                subtitle: Text(fechaTxt),
                trailing: Text(
                  'Bs ${(h['precio'] as num).toStringAsFixed(2)}',
                  style: const TextStyle(fontWeight: FontWeight.bold),
                ),
              );
            }),
          ],
        ),
      ),
    );
  }

  void _agregarProducto(Map<String, dynamic> it) {
    final tieneDesc = it['tiene_descuento'] == true;
    final prod = Producto(
      id: it['producto_id'] as int,
      nombre: it['nombre'] as String? ?? '',
      descripcion: '',
      precio: (it['precio_normal'] as num).toDouble(),
      precioDescuento: tieneDesc ? (it['precio_actual'] as num).toDouble() : null,
      stock: it['stock'] as int? ?? 0,
      empresaId: it['empresa_id'] as int? ?? 0,
      empresaNombre: it['empresa_nombre'] as String? ?? '',
      imagenes: ((it['imagen'] as String?) ?? '').isNotEmpty ? [it['imagen'] as String] : const [],
    );
    context.read<CartService>().agregar(prod);
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text('"${prod.nombre}" agregado al carrito.')),
    );
  }

  void _agregarCanastaTienda(Map<String, dynamic> tienda) {
    final dets = (tienda['detalle_items'] as List?) ?? [];
    int agregados = 0;
    final cart = context.read<CartService>();
    for (final d in dets) {
      if (d['disponible'] == true && d['producto_id'] != null) {
        final prod = Producto(
          id: d['producto_id'] as int,
          nombre: d['producto_nombre'] as String? ?? '',
          descripcion: '',
          precio: (d['precio_unitario'] as num).toDouble(),
          stock: d['stock'] as int? ?? 0,
          empresaId: tienda['empresa_id'] as int,
          empresaNombre: tienda['empresa_nombre'] as String? ?? '',
          imagenes: ((d['imagen'] as String?) ?? '').isNotEmpty ? [d['imagen'] as String] : const [],
        );
        cart.agregar(prod, cantidad: d['cantidad'] as int? ?? 1);
        agregados++;
      }
    }
    if (agregados > 0) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('$agregados producto(s) de ${tienda['empresa_nombre']} agregados al carrito.')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Comparar y Canasta', style: TextStyle(fontWeight: FontWeight.bold)),
        actions: [
          IconButton(
            icon: _ubicando
                ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                : Icon(Icons.my_location, color: _lat != null ? Colors.green : null),
            tooltip: 'Usar mi ubicación GPS',
            onPressed: _ubicando ? null : _detectarGPS,
          ),
          IconButton(
            icon: const Icon(Icons.shopping_cart_outlined),
            onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const CartScreen())),
          ),
        ],
        bottom: TabBar(
          controller: _tabController,
          tabs: const [
            Tab(icon: Icon(Icons.compare_arrows), text: 'Comparar producto'),
            Tab(icon: Icon(Icons.shopping_basket_outlined), text: 'Canasta del Barrio'),
          ],
        ),
      ),
      body: TabBarView(
        controller: _tabController,
        children: [
          _buildTabComparar(),
          _buildTabCanasta(),
        ],
      ),
    );
  }

  Widget _buildTabComparar() {
    final resultados = (_compData?['resultados'] as List?) ?? [];
    final resumen = _compData?['resumen'] as Map<String, dynamic>?;

    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.all(12),
          child: Column(
            children: [
              Row(
                children: [
                  Expanded(
                    flex: 2,
                    child: TextField(
                      controller: _qCtrl,
                      decoration: const InputDecoration(
                        hintText: 'Ej. pan sarnita, leche...',
                        prefixIcon: Icon(Icons.search),
                        isDense: true,
                        border: OutlineInputBorder(),
                      ),
                      textInputAction: TextInputAction.search,
                      onSubmitted: (_) => _comparar(),
                    ),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: TextField(
                      controller: _presupuestoCtrl,
                      keyboardType: const TextInputType.numberWithOptions(decimal: true),
                      decoration: const InputDecoration(
                        hintText: '<= Bs',
                        isDense: true,
                        border: OutlineInputBorder(),
                      ),
                      onSubmitted: (_) => _comparar(),
                    ),
                  ),
                  const SizedBox(width: 6),
                  FilledButton(onPressed: _comparar, child: const Text('Ir')),
                ],
              ),
              const SizedBox(height: 8),
              SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: Row(
                  children: [
                    ChoiceChip(
                      label: const Text('Menor precio'),
                      selected: _orden == 'precio',
                      onSelected: (_) {
                        setState(() => _orden = 'precio');
                        _comparar();
                      },
                    ),
                    const SizedBox(width: 6),
                    ChoiceChip(
                      label: const Text('Más cercano'),
                      selected: _orden == 'distancia',
                      onSelected: (_) {
                        setState(() => _orden = 'distancia');
                        _comparar();
                      },
                    ),
                    const SizedBox(width: 6),
                    ChoiceChip(
                      label: const Text('Reputación'),
                      selected: _orden == 'reputacion',
                      onSelected: (_) {
                        setState(() => _orden = 'reputacion');
                        _comparar();
                      },
                    ),
                    const SizedBox(width: 6),
                    FilterChip(
                      label: const Text('Con stock'),
                      selected: _soloConStock,
                      onSelected: (v) {
                        setState(() => _soloConStock = v);
                        _comparar();
                      },
                    ),
                  ],
                ),
              ),
              if (resumen != null && (resumen['total_resultados'] as int? ?? 0) > 0) ...[
                const SizedBox(height: 6),
                Text(
                  'Mín: Bs ${resumen['precio_minimo']} · Prom: Bs ${resumen['precio_promedio']} · Ahorro potencial: Bs ${resumen['ahorro_potencial']}',
                  style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: Colors.green),
                ),
              ],
            ],
          ),
        ),
        Expanded(
          child: _cargandoComp
              ? const Center(child: CircularProgressIndicator())
              : resultados.isEmpty
                  ? const Center(child: Text('No hay resultados con esos filtros.'))
                  : ListView.separated(
                      padding: const EdgeInsets.fromLTRB(12, 0, 12, 16),
                      itemCount: resultados.length,
                      separatorBuilder: (_, _) => const SizedBox(height: 10),
                      itemBuilder: (context, i) {
                        final it = resultados[i] as Map<String, dynamic>;
                        final img = (it['imagen'] as String?) ?? '';
                        final stock = it['stock'] as int? ?? 0;
                        final dist = it['distancia_km'];
                        final rep = (it['reputacion_promedio'] as num?)?.toDouble() ?? 0;
                        final var30 = (it['variacion_30d_pct'] as num?)?.toDouble() ?? 0;

                        return Card(
                          shape: RoundedRectangleBorder(
                            borderRadius: BorderRadius.circular(14),
                            side: BorderSide(
                              color: it['es_mas_barato'] == true ? Colors.green : Colors.grey.withValues(alpha: 0.25),
                            ),
                          ),
                          child: Padding(
                            padding: const EdgeInsets.all(12),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Wrap(
                                  spacing: 6,
                                  runSpacing: 4,
                                  children: [
                                    if (it['es_mas_barato'] == true)
                                      _pill('Más barato', Colors.green),
                                    if (it['es_mas_cercano'] == true)
                                      _pill('Más cercano', Colors.blue),
                                    if (it['mejor_reputacion'] == true)
                                      _pill('Top reputación', Colors.amber.shade800),
                                  ],
                                ),
                                const SizedBox(height: 6),
                                Row(
                                  children: [
                                    ClipRRect(
                                      borderRadius: BorderRadius.circular(8),
                                      child: SizedBox(
                                        width: 60,
                                        height: 60,
                                        child: img.isNotEmpty
                                            ? Image.network(img, fit: BoxFit.cover)
                                            : Container(color: Colors.grey.shade200, child: const Icon(Icons.store)),
                                      ),
                                    ),
                                    const SizedBox(width: 10),
                                    Expanded(
                                      child: Column(
                                        crossAxisAlignment: CrossAxisAlignment.start,
                                        children: [
                                          Text(
                                            it['empresa_nombre'] as String? ?? '',
                                            style: const TextStyle(fontSize: 11, color: Colors.green, fontWeight: FontWeight.bold),
                                          ),
                                          Text(
                                            it['nombre'] as String? ?? '',
                                            style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14),
                                          ),
                                          Text(
                                            'Bs ${(it['precio_actual'] as num).toStringAsFixed(2)}',
                                            style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800, color: Color(0xFFD97706)),
                                          ),
                                        ],
                                      ),
                                    ),
                                    FilledButton.tonal(
                                      onPressed: stock > 0 ? () => _agregarProducto(it) : null,
                                      child: const Icon(Icons.add_shopping_cart, size: 18),
                                    ),
                                  ],
                                ),
                                const SizedBox(height: 8),
                                Row(
                                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                  children: [
                                    Text('Stock: $stock u.', style: TextStyle(fontSize: 11, color: stock > 0 ? null : Colors.red)),
                                    Text(dist != null ? '$dist km' : 'Sin GPS', style: const TextStyle(fontSize: 11)),
                                    Text(rep > 0 ? '★ $rep' : 'Sin reseñas', style: const TextStyle(fontSize: 11)),
                                    InkWell(
                                      onTap: () => _mostrarHistorial(it),
                                      child: Text(
                                        '30d: ${var30 > 0 ? '+$var30%' : '$var30%'} (ver)',
                                        style: TextStyle(
                                          fontSize: 11,
                                          fontWeight: FontWeight.bold,
                                          color: var30 < 0 ? Colors.green : const Color(0xFFD97706),
                                        ),
                                      ),
                                    ),
                                  ],
                                ),
                              ],
                            ),
                          ),
                        );
                      },
                    ),
        ),
      ],
    );
  }

  Widget _buildTabCanasta() {
    final tiendas = (_canastaData?['tiendas'] as List?) ?? [];
    final mixta = _canastaData?['compra_mixta_optima'] as Map<String, dynamic>?;

    return SingleChildScrollView(
      padding: const EdgeInsets.all(12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const Text('Tu lista de la Canasta del Barrio', style: TextStyle(fontWeight: FontWeight.bold)),
                  const SizedBox(height: 8),
                  Row(
                    children: [
                      Expanded(
                        flex: 3,
                        child: TextField(
                          controller: _terminoCtrl,
                          decoration: const InputDecoration(hintText: 'Ej. azúcar', isDense: true, border: OutlineInputBorder()),
                        ),
                      ),
                      const SizedBox(width: 6),
                      Expanded(
                        child: TextField(
                          controller: _qtyCtrl,
                          keyboardType: TextInputType.number,
                          decoration: const InputDecoration(hintText: 'Cant.', isDense: true, border: OutlineInputBorder()),
                        ),
                      ),
                      const SizedBox(width: 6),
                      IconButton.filled(
                        icon: const Icon(Icons.add),
                        onPressed: () {
                          final t = _terminoCtrl.text.trim();
                          if (t.isEmpty) return;
                          final q = int.tryParse(_qtyCtrl.text.trim()) ?? 1;
                          setState(() {
                            _canastaItems.add({'termino': t, 'cantidad': q < 1 ? 1 : q});
                            _terminoCtrl.clear();
                            _qtyCtrl.text = '1';
                          });
                        },
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 6,
                    runSpacing: 4,
                    children: List.generate(_canastaItems.length, (idx) {
                      final it = _canastaItems[idx];
                      return Chip(
                        label: Text('${it['termino']} x${it['cantidad']}'),
                        onDeleted: () => setState(() => _canastaItems.removeAt(idx)),
                      );
                    }),
                  ),
                  const SizedBox(height: 8),
                  Row(
                    children: [
                      Expanded(
                        child: TextField(
                          controller: _presupuestoCanastaCtrl,
                          keyboardType: const TextInputType.numberWithOptions(decimal: true),
                          decoration: const InputDecoration(
                            hintText: 'Presupuesto <= Bs (opcional)',
                            isDense: true,
                            border: OutlineInputBorder(),
                          ),
                        ),
                      ),
                      const SizedBox(width: 8),
                      FilledButton(
                        onPressed: _cargandoCanasta ? null : _cotizarCanasta,
                        child: const Text('Cotizar'),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
          if (mixta != null && ((mixta['total_bs'] as num?)?.toDouble() ?? 0) > 0) ...[
            const SizedBox(height: 8),
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: Colors.amber.withValues(alpha: 0.15),
                borderRadius: BorderRadius.circular(12),
                border: Border.all(color: Colors.amber),
              ),
              child: Text(
                'Compra mixta óptima (combinando las tiendas más baratas): Bs ${(mixta['total_bs'] as num).toStringAsFixed(2)}',
                style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13),
              ),
            ),
          ],
          const SizedBox(height: 10),
          if (_cargandoCanasta)
            const Padding(padding: EdgeInsets.all(24), child: Center(child: CircularProgressIndicator()))
          else if (tiendas.isEmpty)
            const Padding(
              padding: EdgeInsets.all(24),
              child: Center(child: Text('No hay tiendas con coincidencias para tu lista.')),
            )
          else
            ...tiendas.map((raw) {
              final t = raw as Map<String, dynamic>;
              final dets = (t['detalle_items'] as List?) ?? [];
              return Card(
                margin: const EdgeInsets.only(bottom: 10),
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(14),
                  side: BorderSide(
                    color: t['es_mejor_opcion'] == true ? Colors.green : Colors.grey.withValues(alpha: 0.25),
                  ),
                ),
                child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Wrap(
                                  spacing: 6,
                                  children: [
                                    if (t['es_mejor_opcion'] == true) _pill('Mejor opción', Colors.green),
                                    _pill('${t['items_encontrados']}/${t['items_solicitados']} items', Colors.blueGrey),
                                  ],
                                ),
                                const SizedBox(height: 4),
                                Text(t['empresa_nombre'] as String? ?? '', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16)),
                              ],
                            ),
                          ),
                          Text(
                            'Bs ${(t['total_bs'] as num).toStringAsFixed(2)}',
                            style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800, color: Color(0xFFD97706)),
                          ),
                        ],
                      ),
                      const Divider(height: 16),
                      ...dets.map((d) {
                        final ok = d['disponible'] == true;
                        return Padding(
                          padding: const EdgeInsets.only(bottom: 4),
                          child: Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              Expanded(
                                child: Text(
                                  ok
                                      ? '${d['termino']} x${d['cantidad']}: ${d['producto_nombre']}'
                                      : '${d['termino']} x${d['cantidad']}: No disponible',
                                  style: TextStyle(fontSize: 12, color: ok ? null : Colors.red),
                                  overflow: TextOverflow.ellipsis,
                                ),
                              ),
                              Text(ok ? 'Bs ${(d['subtotal'] as num).toStringAsFixed(2)}' : '—', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold)),
                            ],
                          ),
                        );
                      }),
                      const SizedBox(height: 8),
                      SizedBox(
                        width: double.infinity,
                        child: FilledButton.icon(
                          icon: const Icon(Icons.add_shopping_cart, size: 16),
                          label: const Text('Agregar disponibles al carrito'),
                          onPressed: (t['items_encontrados'] as int? ?? 0) > 0 ? () => _agregarCanastaTienda(t) : null,
                        ),
                      ),
                    ],
                  ),
                ),
              );
            }),
        ],
      ),
    );
  }

  Widget _pill(String txt, Color color) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(color: color.withValues(alpha: 0.15), borderRadius: BorderRadius.circular(999)),
      child: Text(txt, style: TextStyle(fontSize: 10, fontWeight: FontWeight.bold, color: color)),
    );
  }
}
