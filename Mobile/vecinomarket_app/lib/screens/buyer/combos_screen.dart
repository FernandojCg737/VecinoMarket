import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../services/api_client.dart';
import '../../services/auth_service.dart';
import '../../services/cart_service.dart';
import '../auth_screen.dart';
import '../cart_screen.dart';

/// CU31: Armar Combos — lista los combos con precio fijo y cupo disponibles y
/// permite al comprador combinar libremente los productos permitidos hasta
/// completar el cupo, ver su ahorro y agregar el combo al carrito como 1 ítem.
class CombosScreen extends StatefulWidget {
  const CombosScreen({super.key});

  @override
  State<CombosScreen> createState() => _CombosScreenState();
}

class _CombosScreenState extends State<CombosScreen> {
  final _api = ApiClient.instance;
  final _busquedaCtrl = TextEditingController();

  List<dynamic> _combos = [];
  bool _cargando = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _cargarCombos();
  }

  @override
  void dispose() {
    _busquedaCtrl.dispose();
    super.dispose();
  }

  Future<void> _cargarCombos() async {
    setState(() {
      _cargando = true;
      _error = null;
    });
    try {
      final q = _busquedaCtrl.text.trim();
      final res = await _api.get(
        'promociones/combos/',
        params: q.isNotEmpty ? {'q': q} : null,
        autenticado: false,
      );
      if (mounted) {
        setState(() {
          _combos = (res as List?) ?? [];
          _cargando = false;
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          _error = 'No se pudieron cargar los combos disponibles.';
          _cargando = false;
        });
      }
    }
  }

  void _abrirArmador(Map<String, dynamic> combo) {
    Navigator.push(
      context,
      MaterialPageRoute(builder: (_) => _ArmadorComboScreen(combo: combo)),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Armar Combos', style: TextStyle(fontWeight: FontWeight.bold)),
        actions: [
          IconButton(
            icon: const Icon(Icons.shopping_cart_outlined),
            onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const CartScreen())),
          ),
        ],
      ),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(12, 10, 12, 6),
            child: TextField(
              controller: _busquedaCtrl,
              decoration: InputDecoration(
                hintText: 'Buscar combo o tienda...',
                prefixIcon: const Icon(Icons.search),
                filled: true,
                border: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: BorderSide.none),
                suffixIcon: IconButton(
                  icon: const Icon(Icons.arrow_forward),
                  onPressed: _cargarCombos,
                ),
              ),
              textInputAction: TextInputAction.search,
              onSubmitted: (_) => _cargarCombos(),
            ),
          ),
          Expanded(
            child: _cargando
                ? const Center(child: CircularProgressIndicator())
                : _error != null
                    ? Center(
                        child: Column(
                          mainAxisAlignment: MainAxisAlignment.center,
                          children: [
                            Text(_error!),
                            const SizedBox(height: 10),
                            FilledButton(onPressed: _cargarCombos, child: const Text('Reintentar')),
                          ],
                        ),
                      )
                    : _combos.isEmpty
                        ? const Center(
                            child: Padding(
                              padding: EdgeInsets.all(24),
                              child: Text('No hay combos activos en este momento.', textAlign: TextAlign.center),
                            ),
                          )
                        : RefreshIndicator(
                            onRefresh: _cargarCombos,
                            child: ListView.separated(
                              padding: const EdgeInsets.all(12),
                              itemCount: _combos.length,
                              separatorBuilder: (_, _) => const SizedBox(height: 10),
                              itemBuilder: (context, i) {
                                final c = _combos[i] as Map<String, dynamic>;
                                final img = (c['imagen_efectiva'] as String?) ?? '';
                                final ahorro = (c['ahorro_estimado'] as num?)?.toDouble() ?? 0;
                                final req = c['cantidad_requerida'] as int? ?? 2;
                                final precioFijo = double.tryParse(c['precio_fijo'].toString()) ?? 0;
                                final productos = (c['productos_detalle'] as List?) ?? [];

                                return Card(
                                  clipBehavior: Clip.antiAlias,
                                  child: InkWell(
                                    onTap: () => _abrirArmador(c),
                                    child: Column(
                                      crossAxisAlignment: CrossAxisAlignment.start,
                                      children: [
                                        if (img.isNotEmpty)
                                          SizedBox(
                                            height: 140,
                                            width: double.infinity,
                                            child: Image.network(img, fit: BoxFit.cover),
                                          ),
                                        Padding(
                                          padding: const EdgeInsets.all(12),
                                          child: Column(
                                            crossAxisAlignment: CrossAxisAlignment.start,
                                            children: [
                                              Row(
                                                children: [
                                                  Container(
                                                    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                                                    decoration: BoxDecoration(
                                                      color: const Color(0xFFD97706),
                                                      borderRadius: BorderRadius.circular(999),
                                                    ),
                                                    child: Text(
                                                      'Elige $req unid.',
                                                      style: const TextStyle(color: Colors.white, fontSize: 11, fontWeight: FontWeight.bold),
                                                    ),
                                                  ),
                                                  const SizedBox(width: 8),
                                                  if (ahorro > 0)
                                                    Container(
                                                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                                                      decoration: BoxDecoration(
                                                        color: Colors.green.shade700,
                                                        borderRadius: BorderRadius.circular(999),
                                                      ),
                                                      child: Text(
                                                        'Ahorra ~Bs ${ahorro.toStringAsFixed(2)}',
                                                        style: const TextStyle(color: Colors.white, fontSize: 11, fontWeight: FontWeight.bold),
                                                      ),
                                                    ),
                                                ],
                                              ),
                                              const SizedBox(height: 8),
                                              Text(
                                                c['empresa_nombre'] as String? ?? '',
                                                style: const TextStyle(fontSize: 11, color: Colors.green, fontWeight: FontWeight.bold),
                                              ),
                                              Text(
                                                c['nombre'] as String? ?? '',
                                                style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                                              ),
                                              if ((c['descripcion'] as String?)?.isNotEmpty == true) ...[
                                                const SizedBox(height: 4),
                                                Text(
                                                  c['descripcion'] as String,
                                                  style: TextStyle(fontSize: 12, color: Colors.grey.shade600),
                                                  maxLines: 2,
                                                  overflow: TextOverflow.ellipsis,
                                                ),
                                              ],
                                              const SizedBox(height: 10),
                                              Row(
                                                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                                children: [
                                                  Column(
                                                    crossAxisAlignment: CrossAxisAlignment.start,
                                                    children: [
                                                      Text('${productos.length} productos elegibles', style: const TextStyle(fontSize: 11, color: Colors.grey)),
                                                      Text(
                                                        'Bs ${precioFijo.toStringAsFixed(2)}',
                                                        style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800, color: Color(0xFFD97706)),
                                                      ),
                                                    ],
                                                  ),
                                                  FilledButton(
                                                    onPressed: () => _abrirArmador(c),
                                                    child: const Text('Armar combo'),
                                                  ),
                                                ],
                                              ),
                                            ],
                                          ),
                                        ),
                                      ],
                                    ),
                                  ),
                                );
                              },
                            ),
                          ),
          ),
        ],
      ),
    );
  }
}

class _ArmadorComboScreen extends StatefulWidget {
  const _ArmadorComboScreen({required this.combo});
  final Map<String, dynamic> combo;

  @override
  State<_ArmadorComboScreen> createState() => _ArmadorComboScreenState();
}

class _ArmadorComboScreenState extends State<_ArmadorComboScreen> {
  final _api = ApiClient.instance;
  final Map<int, int> _cantidades = {};
  bool _validando = false;

  int get _requerido => widget.combo['cantidad_requerida'] as int? ?? 2;
  double get _precioFijo => double.tryParse(widget.combo['precio_fijo'].toString()) ?? 0;
  List<Map<String, dynamic>> get _productos =>
      ((widget.combo['productos_detalle'] as List?) ?? []).cast<Map<String, dynamic>>();

  int get _totalElegido => _cantidades.values.fold(0, (acc, v) => acc + v);

  double get _valorIndividual {
    double total = 0;
    for (final p in _productos) {
      final pid = p['id'] as int;
      final q = _cantidades[pid] ?? 0;
      final precio = (p['precio_actual'] as num?)?.toDouble() ?? 0;
      total += q * precio;
    }
    return total;
  }

  void _cambiar(Map<String, dynamic> p, int delta) {
    final pid = p['id'] as int;
    final stock = p['stock'] as int? ?? 0;
    final actual = _cantidades[pid] ?? 0;
    final nuevo = actual + delta;
    if (nuevo < 0 || nuevo > stock) return;
    if (delta > 0 && _totalElegido >= _requerido) return;
    setState(() {
      if (nuevo == 0) {
        _cantidades.remove(pid);
      } else {
        _cantidades[pid] = nuevo;
      }
    });
  }

  Future<void> _confirmar() async {
    final auth = context.read<AuthService>();
    if (auth.usuario == null) {
      await Navigator.push(context, MaterialPageRoute(builder: (_) => const AuthScreen()));
      return;
    }
    if ((auth.usuario?['rol'] ?? '').toString().toUpperCase() != 'COMPRADOR') {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Inicia sesión con una cuenta de comprador para agregar combos al carrito.')),
      );
      return;
    }

    final seleccion = _productos
        .where((p) => (_cantidades[p['id'] as int] ?? 0) > 0)
        .map((p) => {
              'producto_id': p['id'] as int,
              'nombre': p['nombre'] as String,
              'cantidad': _cantidades[p['id'] as int]!,
            })
        .toList();

    setState(() => _validando = true);
    try {
      final comboId = widget.combo['id'] as int;
      final res = await _api.post(
        'promociones/combos/$comboId/validar-seleccion/',
        {'seleccion': seleccion},
        autenticado: false,
      );
      if (!mounted) return;
      final ahorro = (res['ahorro_bs'] as num?)?.toDouble() ?? 0;
      context.read<CartService>().agregarCombo(
            comboId: comboId,
            nombre: widget.combo['nombre'] as String? ?? 'Combo',
            precioFijo: _precioFijo,
            empresaId: widget.combo['empresa'] as int? ?? 0,
            empresaNombre: widget.combo['empresa_nombre'] as String? ?? '',
            imagenUrl: widget.combo['imagen_efectiva'] as String?,
            seleccion: ((res['seleccion'] as List?) ?? seleccion).cast<Map<String, dynamic>>(),
          );

      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            ahorro > 0
                ? 'Combo agregado al carrito (ahorraste Bs ${ahorro.toStringAsFixed(2)})'
                : 'Combo agregado al carrito',
          ),
          action: SnackBarAction(
            label: 'Ver carrito',
            onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const CartScreen())),
          ),
        ),
      );
      Navigator.pop(context);
    } on ApiException catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.mensaje)));
      }
    } finally {
      if (mounted) setState(() => _validando = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final faltan = (_requerido - _totalElegido).clamp(0, _requerido);
    final progreso = (_totalElegido / _requerido).clamp(0.0, 1.0);
    final ahorroLocal = (_valorIndividual - _precioFijo).clamp(0.0, double.infinity);

    return Scaffold(
      appBar: AppBar(title: Text(widget.combo['nombre'] as String? ?? 'Armar combo')),
      body: Column(
        children: [
          Container(
            padding: const EdgeInsets.all(14),
            color: Theme.of(context).colorScheme.surfaceContainerHighest,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Text(
                      '$_totalElegido de $_requerido unidades',
                      style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 15),
                    ),
                    Text(
                      faltan == 0 ? '¡Completo!' : 'Faltan $faltan',
                      style: TextStyle(
                        fontWeight: FontWeight.bold,
                        color: faltan == 0 ? Colors.green : const Color(0xFFD97706),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                LinearProgressIndicator(
                  value: progreso,
                  minHeight: 8,
                  borderRadius: BorderRadius.circular(999),
                  color: faltan == 0 ? Colors.green : const Color(0xFFD97706),
                ),
                const SizedBox(height: 8),
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Text('Individual: Bs ${_valorIndividual.toStringAsFixed(2)}', style: const TextStyle(fontSize: 12)),
                    if (_totalElegido > 0 && ahorroLocal > 0)
                      Text(
                        'Ahorras Bs ${ahorroLocal.toStringAsFixed(2)}',
                        style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: Colors.green),
                      ),
                  ],
                ),
              ],
            ),
          ),
          Expanded(
            child: ListView.separated(
              padding: const EdgeInsets.all(12),
              itemCount: _productos.length,
              separatorBuilder: (_, _) => const SizedBox(height: 8),
              itemBuilder: (context, i) {
                final p = _productos[i];
                final pid = p['id'] as int;
                final qty = _cantidades[pid] ?? 0;
                final stock = p['stock'] as int? ?? 0;
                final img = (p['imagen'] as String?) ?? '';
                final precio = (p['precio_actual'] as num?)?.toDouble() ?? 0;
                final sinStock = stock <= 0 || p['estado'] != 'ACTIVO';

                return Card(
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(12),
                    side: BorderSide(
                      color: qty > 0 ? const Color(0xFFD97706) : Colors.transparent,
                      width: 1.5,
                    ),
                  ),
                  child: ListTile(
                    leading: ClipRRect(
                      borderRadius: BorderRadius.circular(8),
                      child: SizedBox(
                        width: 52,
                        height: 52,
                        child: img.isNotEmpty
                            ? Image.network(img, fit: BoxFit.cover)
                            : Container(color: Colors.grey.shade200, child: const Icon(Icons.inventory_2)),
                      ),
                    ),
                    title: Text(p['nombre'] as String? ?? '', style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 14)),
                    subtitle: Text('Normal: Bs ${precio.toStringAsFixed(2)} · Stock: $stock', style: const TextStyle(fontSize: 12)),
                    trailing: sinStock
                        ? const Text('Sin stock', style: TextStyle(color: Colors.red, fontSize: 11, fontWeight: FontWeight.bold))
                        : Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              IconButton(
                                icon: const Icon(Icons.remove_circle_outline),
                                onPressed: qty > 0 ? () => _cambiar(p, -1) : null,
                              ),
                              Text('$qty', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 15)),
                              IconButton(
                                icon: const Icon(Icons.add_circle_outline),
                                onPressed: (_totalElegido < _requerido && qty < stock) ? () => _cambiar(p, 1) : null,
                              ),
                            ],
                          ),
                  ),
                );
              },
            ),
          ),
          SafeArea(
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: SizedBox(
                width: double.infinity,
                child: FilledButton.icon(
                  style: FilledButton.styleFrom(padding: const EdgeInsets.symmetric(vertical: 14)),
                  icon: _validando
                      ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                      : const Icon(Icons.add_shopping_cart),
                  label: Text('Agregar combo (Bs ${_precioFijo.toStringAsFixed(2)})'),
                  onPressed: (_totalElegido == _requerido && !_validando) ? _confirmar : null,
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}
