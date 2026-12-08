import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Scale,
  ShoppingBasket,
  Search,
  MapPin,
  Star,
  TrendingDown,
  TrendingUp,
  ShoppingCart,
  Plus,
  Trash2,
  CheckCircle2,
  Award,
  Sparkles,
  History,
} from 'lucide-react';
import API from '../api/axios';
import { useCart } from '../context/CartContext';
import { useCatalogo } from '../context/CatalogoContext';
import { useCurrency } from '../context/CurrencyContext';

export default function ComparadorPrecios({ initialTab = 'comparar' }) {
  const { categorias } = useCatalogo();
  const { agregarAlCarrito } = useCart();
  const { formatearPrecio } = useCurrency();

  const [tab, setTab] = useState(initialTab); // 'comparar' | 'canasta'
  const [coords, setCoords] = useState(null); // { lat, lon }
  const [ubicando, setUbicando] = useState(false);

  // Estado Tab 1: Comparador lado a lado
  const [q, setQ] = useState('');
  const [categoriaId, setCategoriaId] = useState('');
  const [precioMax, setPrecioMax] = useState('');
  const [soloConStock, setSoloConStock] = useState(false);
  const [orden, setOrden] = useState('precio');
  const [cargandoComp, setCargandoComp] = useState(false);
  const [compData, setCompData] = useState(null);
  const [historialAbiertoId, setHistorialAbiertoId] = useState(null);

  // Estado Tab 2: Canasta del Barrio
  const [nuevoTermino, setNuevoTermino] = useState('');
  const [nuevaCantidad, setNuevaCantidad] = useState(1);
  const [canastaItems, setCanastaItems] = useState([
    { termino: 'pan', cantidad: 5 },
    { termino: 'leche', cantidad: 2 },
  ]);
  const [presupuestoCanasta, setPresupuestoCanasta] = useState('');
  const [cargandoCanasta, setCargandoCanasta] = useState(false);
  const [canastaData, setCanastaData] = useState(null);
  const [mensajeCarrito, setMensajeCarrito] = useState('');

  useEffect(() => {
    setTab(initialTab);
  }, [initialTab]);

  function detectarUbicacion() {
    if (!navigator.geolocation) return;
    setUbicando(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setCoords({ lat: pos.coords.latitude, lon: pos.coords.longitude });
        setUbicando(false);
      },
      () => setUbicando(false),
      { timeout: 6000 }
    );
  }

  function ejecutarComparacion(e) {
    if (e) e.preventDefault();
    setCargandoComp(true);
    API.get('catalogo/comparar/', {
      params: {
        q: q.trim() || undefined,
        categoria: categoriaId || undefined,
        precio_max: precioMax || undefined,
        solo_con_stock: soloConStock ? 'true' : undefined,
        orden,
        lat: coords?.lat,
        lon: coords?.lon,
      },
    })
      .then((res) => setCompData(res.data))
      .catch(() => setCompData(null))
      .finally(() => setCargandoComp(false));
  }

  useEffect(() => {
    ejecutarComparacion();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [orden, soloConStock, coords]);

  function agregarItemCanasta(e) {
    e.preventDefault();
    const t = nuevoTermino.trim();
    if (!t) return;
    setCanastaItems((prev) => [...prev, { termino: t, cantidad: Math.max(1, Number(nuevaCantidad) || 1) }]);
    setNuevoTermino('');
    setNuevaCantidad(1);
  }

  function cotizarCanasta() {
    if (canastaItems.length === 0) return;
    setCargandoCanasta(true);
    setMensajeCarrito('');
    API.post('catalogo/canasta-barrio/', {
      items: canastaItems,
      presupuesto_max: presupuestoCanasta || undefined,
      lat: coords?.lat,
      lon: coords?.lon,
    })
      .then((res) => setCanastaData(res.data))
      .catch(() => setCanastaData(null))
      .finally(() => setCargandoCanasta(false));
  }

  useEffect(() => {
    if (tab === 'canasta') cotizarCanasta();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tab, coords]);

  function agregarResultadoAlCarrito(item, cantidad = 1) {
    const ok = agregarAlCarrito(
      {
        id: item.producto_id,
        nombre: item.nombre,
        precio: item.precio_normal,
        precio_descuento: item.tiene_descuento ? item.precio_actual : null,
        imagen: item.imagen || '/logo.png',
        empresa: item.empresa_nombre,
        empresaId: item.empresa_id,
      },
      cantidad
    );
    if (ok) {
      setMensajeCarrito(`"${item.nombre}" agregado al carrito.`);
      setTimeout(() => setMensajeCarrito(''), 3000);
    }
  }

  function agregarTodaCanastaTienda(tienda) {
    let agregados = 0;
    for (const det of tienda.detalle_items || []) {
      if (det.producto_id && det.disponible) {
        const ok = agregarAlCarrito(
          {
            id: det.producto_id,
            nombre: det.producto_nombre,
            precio: det.precio_unitario,
            precio_descuento: null,
            imagen: det.imagen || '/logo.png',
            empresa: tienda.empresa_nombre,
            empresaId: tienda.empresa_id,
          },
          det.cantidad
        );
        if (!ok) return;
        agregados += 1;
      }
    }
    if (agregados > 0) {
      setMensajeCarrito(`Se agregaron ${agregados} productos de ${tienda.empresa_nombre} a tu carrito.`);
      setTimeout(() => setMensajeCarrito(''), 4000);
    }
  }

  return (
    <div className="mx-auto max-w-7xl px-4 py-8">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 mb-6">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <Scale className="text-brand-600 dark:text-brand-400" size={26} />
            <h1 className="text-2xl font-bold text-gray-900 dark:text-gray-100">
              Comparar Precios y Canasta del Barrio
            </h1>
          </div>
          <p className="text-sm text-gray-500 dark:text-gray-400">
            CU32 · Compara precios lado a lado entre tiendas cercanas (distancia PostGIS, stock, reputación e historial del último mes) o cotiza tu lista completa.
          </p>
        </div>

        <button
          type="button"
          onClick={detectarUbicacion}
          disabled={ubicando}
          className={`inline-flex items-center gap-1.5 rounded-full border px-4 py-2 text-xs font-semibold transition ${
            coords
              ? 'border-green-500 bg-green-50 dark:bg-green-950/30 text-green-700 dark:text-green-300'
              : 'border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-900 text-gray-700 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-gray-800'
          }`}
        >
          <MapPin size={14} />
          {ubicando ? 'Ubicando...' : coords ? 'GPS activo' : 'Usar mi ubicación GPS'}
        </button>
      </div>

      {/* Selector de pestañas */}
      <div className="flex gap-2 border-b border-gray-200 dark:border-gray-800 mb-6">
        <button
          type="button"
          onClick={() => setTab('comparar')}
          className={`inline-flex items-center gap-2 px-4 py-2.5 text-sm font-semibold border-b-2 transition ${
            tab === 'comparar'
              ? 'border-brand-600 text-brand-600 dark:text-brand-400'
              : 'border-transparent text-gray-500 hover:text-gray-800 dark:hover:text-gray-200'
          }`}
        >
          <Scale size={16} /> Comparar producto
        </button>
        <button
          type="button"
          onClick={() => setTab('canasta')}
          className={`inline-flex items-center gap-2 px-4 py-2.5 text-sm font-semibold border-b-2 transition ${
            tab === 'canasta'
              ? 'border-brand-600 text-brand-600 dark:text-brand-400'
              : 'border-transparent text-gray-500 hover:text-gray-800 dark:hover:text-gray-200'
          }`}
        >
          <ShoppingBasket size={16} /> Canasta del Barrio
        </button>
      </div>

      {mensajeCarrito && (
        <div className="mb-4 flex items-center justify-between rounded-xl bg-green-50 dark:bg-green-950/40 border border-green-200 dark:border-green-800 px-4 py-2.5 text-sm text-green-700 dark:text-green-300">
          <span className="flex items-center gap-2 font-medium">
            <CheckCircle2 size={16} /> {mensajeCarrito}
          </span>
          <Link to="/carrito" className="font-bold underline">Ver carrito</Link>
        </div>
      )}

      {tab === 'comparar' ? (
        <div>
          <form
            onSubmit={ejecutarComparacion}
            className="rounded-2xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4 mb-6 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3"
          >
            <div className="lg:col-span-2 relative">
              <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
              <input
                type="text"
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder="Ej. pan sarnita, leche, arroz..."
                className="w-full rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 pl-9 pr-3 py-2 text-sm text-gray-900 dark:text-gray-100"
              />
            </div>

            <select
              value={categoriaId}
              onChange={(e) => setCategoriaId(e.target.value)}
              className="rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 px-3 py-2 text-sm text-gray-900 dark:text-gray-100"
            >
              <option value="">Todas las categorías</option>
              {categorias.map((c) => (
                <option key={c.id} value={c.id}>{c.nombre}</option>
              ))}
            </select>

            <input
              type="number"
              min="1"
              step="0.5"
              value={precioMax}
              onChange={(e) => setPrecioMax(e.target.value)}
              placeholder="Presupuesto <= Bs."
              className="rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 px-3 py-2 text-sm text-gray-900 dark:text-gray-100"
            />

            <select
              value={orden}
              onChange={(e) => setOrden(e.target.value)}
              className="rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 px-3 py-2 text-sm text-gray-900 dark:text-gray-100"
            >
              <option value="precio">Menor precio</option>
              <option value="distancia">Más cercano</option>
              <option value="reputacion">Mejor reputación</option>
            </select>

            <div className="flex items-center gap-2">
              <button
                type="submit"
                className="flex-1 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700"
              >
                Comparar
              </button>
            </div>

            <label className="sm:col-span-2 lg:col-span-6 flex items-center gap-2 text-xs text-gray-600 dark:text-gray-400 cursor-pointer">
              <input
                type="checkbox"
                checked={soloConStock}
                onChange={(e) => setSoloConStock(e.target.checked)}
                className="accent-brand-600"
              />
              Mostrar solo tiendas con stock disponible
            </label>
          </form>

          {compData?.resumen && compData.resumen.total_resultados > 0 && (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-6">
              <div className="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-3">
                <span className="text-xs text-gray-400">Opciones encontradas</span>
                <p className="text-xl font-bold text-gray-900 dark:text-gray-100">{compData.resumen.total_resultados}</p>
              </div>
              <div className="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-3">
                <span className="text-xs text-gray-400">Mejor precio</span>
                <p className="text-xl font-bold text-green-600 dark:text-green-400">{formatearPrecio(compData.resumen.precio_minimo)}</p>
              </div>
              <div className="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-3">
                <span className="text-xs text-gray-400">Precio promedio</span>
                <p className="text-xl font-bold text-gray-900 dark:text-gray-100">{formatearPrecio(compData.resumen.precio_promedio)}</p>
              </div>
              <div className="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-3">
                <span className="text-xs text-gray-400">Ahorro potencial</span>
                <p className="text-xl font-bold text-brand-600 dark:text-brand-400">{formatearPrecio(compData.resumen.ahorro_potencial)}</p>
              </div>
            </div>
          )}

          {cargandoComp ? (
            <p className="text-center py-12 text-sm text-gray-400">Comparando tiendas...</p>
          ) : !compData?.resultados?.length ? (
            <div className="rounded-2xl border border-dashed border-gray-300 dark:border-gray-700 p-10 text-center text-sm text-gray-500">
              No se encontraron productos con esos filtros. Prueba otra búsqueda o quita el límite de presupuesto.
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {compData.resultados.map((it) => {
                const abiertoHist = historialAbiertoId === it.producto_id;
                return (
                  <div
                    key={it.producto_id}
                    className={`rounded-2xl border p-4 bg-white dark:bg-gray-900 flex flex-col justify-between transition ${
                      it.es_mas_barato
                        ? 'border-green-500 ring-1 ring-green-500/30'
                        : 'border-gray-200 dark:border-gray-800'
                    }`}
                  >
                    <div>
                      <div className="flex flex-wrap gap-1.5 mb-3">
                        {it.es_mas_barato && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-green-100 dark:bg-green-900/40 px-2.5 py-0.5 text-[11px] font-bold text-green-700 dark:text-green-300">
                            <Award size={12} /> Más barato
                          </span>
                        )}
                        {it.es_mas_cercano && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-blue-100 dark:bg-blue-900/40 px-2.5 py-0.5 text-[11px] font-bold text-blue-700 dark:text-blue-300">
                            <MapPin size={12} /> Más cercano
                          </span>
                        )}
                        {it.mejor_reputacion && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 dark:bg-amber-900/40 px-2.5 py-0.5 text-[11px] font-bold text-amber-700 dark:text-amber-300">
                            <Star size={12} /> Top reputación
                          </span>
                        )}
                      </div>

                      <div className="flex gap-3 mb-3">
                        <img
                          src={it.imagen || '/logo.png'}
                          alt={it.nombre}
                          className="h-20 w-20 rounded-xl object-cover bg-gray-100 shrink-0"
                        />
                        <div className="min-w-0 flex-1">
                          <p className="text-xs font-semibold text-green-600 dark:text-green-400 truncate">
                            {it.empresa_nombre}
                          </p>
                          <Link
                            to={`/productos/${it.producto_id}`}
                            className="font-bold text-gray-900 dark:text-gray-100 hover:text-brand-600 line-clamp-2"
                          >
                            {it.nombre}
                          </Link>
                          <div className="flex items-baseline gap-2 mt-1">
                            <span className="text-xl font-extrabold text-brand-600 dark:text-brand-400">
                              {formatearPrecio(it.precio_actual)}
                            </span>
                            {it.tiene_descuento && (
                              <span className="text-xs text-gray-400 line-through">
                                {formatearPrecio(it.precio_normal)}
                              </span>
                            )}
                          </div>
                        </div>
                      </div>

                      <div className="grid grid-cols-3 gap-2 text-center rounded-xl bg-gray-50 dark:bg-gray-800/70 p-2 text-xs mb-3">
                        <div>
                          <span className="text-[10px] text-gray-400 block">Stock</span>
                          <span className={`font-bold ${it.stock > 0 ? 'text-gray-800 dark:text-gray-200' : 'text-red-500'}`}>
                            {it.stock > 0 ? `${it.stock} u.` : 'Agotado'}
                          </span>
                        </div>
                        <div>
                          <span className="text-[10px] text-gray-400 block">Distancia</span>
                          <span className="font-bold text-gray-800 dark:text-gray-200">
                            {it.distancia_km != null ? `${it.distancia_km} km` : '—'}
                          </span>
                        </div>
                        <div>
                          <span className="text-[10px] text-gray-400 block">Reputación</span>
                          <span className="font-bold text-amber-600 dark:text-amber-400">
                            {it.reputacion_promedio > 0 ? `★ ${it.reputacion_promedio}` : 'Sin reseñas'}
                          </span>
                        </div>
                      </div>

                      <div className="flex items-center justify-between text-xs mb-3">
                        <span className="inline-flex items-center gap-1 text-gray-500 dark:text-gray-400">
                          {it.variacion_30d_pct < 0 ? (
                            <TrendingDown size={14} className="text-green-600" />
                          ) : it.variacion_30d_pct > 0 ? (
                            <TrendingUp size={14} className="text-red-500" />
                          ) : (
                            <History size={14} className="text-gray-400" />
                          )}
                          Último mes:{' '}
                          <strong
                            className={
                              it.variacion_30d_pct < 0
                                ? 'text-green-600'
                                : it.variacion_30d_pct > 0
                                  ? 'text-red-500'
                                  : ''
                            }
                          >
                            {it.variacion_30d_pct > 0 ? `+${it.variacion_30d_pct}%` : `${it.variacion_30d_pct}%`}
                          </strong>
                        </span>
                        <button
                          type="button"
                          onClick={() => setHistorialAbiertoId(abiertoHist ? null : it.producto_id)}
                          className="text-brand-600 dark:text-brand-400 font-medium hover:underline"
                        >
                          {abiertoHist ? 'Ocultar historial' : 'Ver historial (30d)'}
                        </button>
                      </div>

                      {abiertoHist && (
                        <div className="mb-3 rounded-lg border border-gray-100 dark:border-gray-800 bg-gray-50 dark:bg-gray-800/40 p-2.5 text-xs space-y-1 max-h-32 overflow-y-auto">
                          {(it.historial_30d || []).map((h, idx) => (
                            <div key={idx} className="flex justify-between text-gray-600 dark:text-gray-300">
                              <span>{new Date(h.fecha).toLocaleDateString()} · {h.motivo}</span>
                              <span className="font-semibold">{formatearPrecio(h.precio)}</span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>

                    <button
                      type="button"
                      disabled={it.stock <= 0}
                      onClick={() => agregarResultadoAlCarrito(it, 1)}
                      className="w-full inline-flex items-center justify-center gap-1.5 rounded-full bg-brand-600 px-4 py-2 text-xs font-semibold text-white hover:bg-brand-700 disabled:opacity-40 transition"
                    >
                      <ShoppingCart size={14} /> Agregar al carrito
                    </button>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Lista de la canasta */}
          <div className="rounded-2xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-5 h-fit space-y-4">
            <h2 className="font-bold text-lg text-gray-900 dark:text-gray-100">Tu lista de compras</h2>
            <form onSubmit={agregarItemCanasta} className="flex gap-2">
              <input
                type="text"
                value={nuevoTermino}
                onChange={(e) => setNuevoTermino(e.target.value)}
                placeholder="Ej. azúcar, huevo..."
                className="flex-1 min-w-0 rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 px-3 py-2 text-sm text-gray-900 dark:text-gray-100"
              />
              <input
                type="number"
                min={1}
                value={nuevaCantidad}
                onChange={(e) => setNuevaCantidad(Number(e.target.value))}
                className="w-16 rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 px-2 py-2 text-sm text-center text-gray-900 dark:text-gray-100"
              />
              <button
                type="submit"
                className="rounded-lg bg-brand-600 px-3 py-2 text-white hover:bg-brand-700"
                title="Agregar a la lista"
              >
                <Plus size={18} />
              </button>
            </form>

            <div className="space-y-2">
              {canastaItems.map((it, idx) => (
                <div key={idx} className="flex items-center justify-between rounded-lg bg-gray-50 dark:bg-gray-800 px-3 py-2 text-sm">
                  <span className="font-medium text-gray-800 dark:text-gray-200">
                    {it.termino} <span className="text-xs text-gray-400">× {it.cantidad}</span>
                  </span>
                  <button
                    type="button"
                    onClick={() => setCanastaItems((prev) => prev.filter((_, i) => i !== idx))}
                    className="text-red-500 hover:text-red-600"
                  >
                    <Trash2 size={15} />
                  </button>
                </div>
              ))}
            </div>

            <div>
              <label className="block text-xs font-medium text-gray-500 dark:text-gray-400 mb-1">
                Presupuesto máximo opcional (Bs.)
              </label>
              <input
                type="number"
                min="1"
                value={presupuestoCanasta}
                onChange={(e) => setPresupuestoCanasta(e.target.value)}
                placeholder="Ej. 80"
                className="w-full rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 px-3 py-2 text-sm text-gray-900 dark:text-gray-100"
              />
            </div>

            <button
              type="button"
              onClick={cotizarCanasta}
              disabled={canastaItems.length === 0 || cargandoCanasta}
              className="w-full rounded-full bg-brand-600 py-2.5 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-40"
            >
              {cargandoCanasta ? 'Calculando mejor tienda...' : 'Calcular dónde sale más barato'}
            </button>
          </div>

          {/* Resultados de la canasta */}
          <div className="lg:col-span-2 space-y-4">
            {canastaData?.compra_mixta_optima?.total_bs > 0 && (
              <div className="rounded-2xl border border-amber-200 dark:border-amber-800 bg-amber-50/70 dark:bg-amber-950/30 p-4 flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2 text-sm text-amber-900 dark:text-amber-200">
                  <Sparkles size={18} className="text-amber-600 shrink-0" />
                  <span>
                    <strong>Compra mixta óptima (combinando las tiendas más baratas):</strong>{' '}
                    {formatearPrecio(canastaData.compra_mixta_optima.total_bs)}
                  </span>
                </div>
              </div>
            )}

            {cargandoCanasta ? (
              <p className="text-sm text-gray-400 py-8 text-center">Calculando cotización...</p>
            ) : !canastaData?.tiendas?.length ? (
              <div className="rounded-2xl border border-dashed border-gray-300 dark:border-gray-700 p-10 text-center text-sm text-gray-500">
                Agrega productos a tu lista y presiona &quot;Calcular dónde sale más barato&quot;.
              </div>
            ) : (
              canastaData.tiendas.map((t) => (
                <div
                  key={t.empresa_id}
                  className={`rounded-2xl border bg-white dark:bg-gray-900 p-5 ${
                    t.es_mejor_opcion
                      ? 'border-green-500 ring-1 ring-green-500/30'
                      : 'border-gray-200 dark:border-gray-800'
                  }`}
                >
                  <div className="flex flex-wrap items-start justify-between gap-3 mb-4">
                    <div>
                      <div className="flex flex-wrap items-center gap-2 mb-1">
                        <h3 className="text-lg font-bold text-gray-900 dark:text-gray-100">{t.empresa_nombre}</h3>
                        {t.es_mejor_opcion && (
                          <span className="rounded-full bg-green-100 dark:bg-green-900/40 px-2.5 py-0.5 text-xs font-bold text-green-700 dark:text-green-300">
                            Mejor opción
                          </span>
                        )}
                        <span
                          className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                            t.canasta_completa
                              ? 'bg-emerald-50 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-300'
                              : 'bg-gray-100 dark:bg-gray-800 text-gray-600 dark:text-gray-300'
                          }`}
                        >
                          {t.items_encontrados} de {t.items_solicitados} productos
                        </span>
                        {!t.dentro_presupuesto && (
                          <span className="rounded-full bg-red-100 dark:bg-red-900/30 px-2.5 py-0.5 text-xs font-semibold text-red-600 dark:text-red-300">
                            Supera tu presupuesto
                          </span>
                        )}
                      </div>
                      <p className="text-xs text-gray-500 dark:text-gray-400">
                        {t.distancia_km != null ? `${t.distancia_km} km de ti · ` : ''}
                        {t.reputacion_promedio > 0 ? `★ ${t.reputacion_promedio} (${t.total_valoraciones} reseñas)` : 'Sin reseñas'}
                      </p>
                    </div>

                    <div className="text-right">
                      <span className="text-xs text-gray-400 block">Total canasta</span>
                      <span className="text-2xl font-extrabold text-brand-600 dark:text-brand-400">
                        {formatearPrecio(t.total_bs)}
                      </span>
                      {t.ahorro_vs_mas_cara > 0 && (
                        <span className="block text-[11px] font-semibold text-green-600 dark:text-green-400">
                          Ahorras {formatearPrecio(t.ahorro_vs_mas_cara)}
                        </span>
                      )}
                    </div>
                  </div>

                  <div className="space-y-2 border-t border-gray-100 dark:border-gray-800 pt-3 mb-4 text-xs">
                    {t.detalle_items.map((det, idx) => (
                      <div key={idx} className="flex items-center justify-between gap-2">
                        <div className="min-w-0">
                          <span className="font-semibold text-gray-700 dark:text-gray-200">
                            {det.termino} × {det.cantidad}:{' '}
                          </span>
                          {det.disponible ? (
                            <span className="text-gray-600 dark:text-gray-400">
                              {det.producto_nombre} ({formatearPrecio(det.precio_unitario)} c/u)
                            </span>
                          ) : (
                            <span className="text-red-500">
                              {det.sin_stock_suficiente ? `Stock insuficiente (${det.stock})` : 'No disponible'}
                            </span>
                          )}
                        </div>
                        <span className="font-bold text-gray-900 dark:text-gray-100 shrink-0">
                          {det.disponible ? formatearPrecio(det.subtotal) : '—'}
                        </span>
                      </div>
                    ))}
                  </div>

                  <button
                    type="button"
                    onClick={() => agregarTodaCanastaTienda(t)}
                    disabled={t.items_encontrados === 0}
                    className="inline-flex items-center gap-1.5 rounded-full bg-brand-600 px-5 py-2 text-xs font-semibold text-white hover:bg-brand-700 disabled:opacity-40"
                  >
                    <ShoppingCart size={14} /> Agregar disponibles al carrito
                  </button>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}
