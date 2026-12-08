import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  PackagePlus,
  Plus,
  Minus,
  ShoppingCart,
  Sparkles,
  Store,
  CheckCircle2,
  ArrowLeft,
  Search,
} from 'lucide-react';
import API from '../api/axios';
import { useCart } from '../context/CartContext';
import { useCurrency } from '../context/CurrencyContext';

export default function Combos() {
  const { id: paramId } = useParams();
  const navigate = useNavigate();
  const { agregarComboAlCarrito } = useCart();
  const { formatearPrecio } = useCurrency();

  const [combos, setCombos] = useState([]);
  const [busqueda, setBusqueda] = useState('');
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState('');

  // Combo actualmente abierto en el armador
  const [comboActivo, setComboActivo] = useState(null);
  const [cantidades, setCantidades] = useState({}); // { [productoId]: number }
  const [validacion, setValidacion] = useState(null);
  const [errorArmador, setErrorArmador] = useState('');
  const [agregadoMsg, setAgregadoMsg] = useState('');

  useEffect(() => {
    setCargando(true);
    API.get('promociones/combos/', { params: { q: busqueda || undefined } })
      .then((res) => {
        const lista = Array.isArray(res.data) ? res.data : [];
        setCombos(lista);
        setError('');
        if (paramId) {
          const encontrado = lista.find((c) => String(c.id) === String(paramId));
          if (encontrado) abrirArmador(encontrado);
        }
      })
      .catch(() => setError('No se pudieron cargar los combos disponibles.'))
      .finally(() => setCargando(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [busqueda, paramId]);

  function abrirArmador(combo) {
    setComboActivo(combo);
    setCantidades({});
    setValidacion(null);
    setErrorArmador('');
    setAgregadoMsg('');
  }

  const totalElegido = useMemo(
    () => Object.values(cantidades).reduce((acc, n) => acc + (n || 0), 0),
    [cantidades]
  );

  const calculoLocal = useMemo(() => {
    if (!comboActivo) return { individual: 0, ahorro: 0, pct: 0 };
    let individual = 0;
    for (const p of comboActivo.productos_detalle || []) {
      const q = cantidades[p.id] || 0;
      individual += q * Number(p.precio_actual || p.precio || 0);
    }
    const fijo = Number(comboActivo.precio_fijo || 0);
    const ahorro = Math.max(0, individual - fijo);
    const pct = individual > 0 ? Math.round((ahorro / individual) * 1000) / 10 : 0;
    return { individual, ahorro, pct };
  }, [comboActivo, cantidades]);

  function cambiarCantidad(prod, delta) {
    if (!comboActivo) return;
    setErrorArmador('');
    setAgregadoMsg('');
    setCantidades((prev) => {
      const actual = prev[prod.id] || 0;
      const nuevo = actual + delta;
      if (nuevo < 0) return prev;
      if (delta > 0 && totalElegido >= comboActivo.cantidad_requerida) return prev;
      if (nuevo > (prod.stock ?? 0)) return prev;
      const copia = { ...prev, [prod.id]: nuevo };
      if (nuevo === 0) delete copia[prod.id];
      return copia;
    });
  }

  async function confirmarCombo() {
    if (!comboActivo) return;
    if (totalElegido !== comboActivo.cantidad_requerida) {
      setErrorArmador(
        `Debes completar exactamente ${comboActivo.cantidad_requerida} unidades (llevas ${totalElegido}).`
      );
      return;
    }
    const seleccion = (comboActivo.productos_detalle || [])
      .filter((p) => (cantidades[p.id] || 0) > 0)
      .map((p) => ({
        producto_id: p.id,
        nombre: p.nombre,
        cantidad: cantidades[p.id],
      }));

    try {
      const { data } = await API.post(`promociones/combos/${comboActivo.id}/validar-seleccion/`, {
        seleccion,
      });
      setValidacion(data);
      const ok = agregarComboAlCarrito(comboActivo, data.seleccion, data.ahorro_bs, 1);
      if (ok) {
        setAgregadoMsg(`"${comboActivo.nombre}" agregado al carrito (ahorraste ${formatearPrecio(data.ahorro_bs)}).`);
      }
    } catch (err) {
      setErrorArmador(err?.response?.data?.detail || 'No se pudo validar tu combinación.');
    }
  }

  if (comboActivo) {
    const req = comboActivo.cantidad_requerida;
    const faltan = Math.max(0, req - totalElegido);
    const pctProgreso = Math.min(100, Math.round((totalElegido / req) * 100));

    return (
      <div className="mx-auto max-w-5xl px-4 py-8">
        <button
          onClick={() => {
            setComboActivo(null);
            if (paramId) navigate('/combos');
          }}
          className="inline-flex items-center gap-1.5 text-sm font-medium text-brand-600 dark:text-brand-400 hover:underline mb-4"
        >
          <ArrowLeft size={16} /> Volver a todos los combos
        </button>

        <div className="rounded-2xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-6 shadow-sm">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-gray-100 dark:border-gray-800 pb-5 mb-5">
            <div>
              <div className="flex items-center gap-2 text-xs font-semibold text-green-600 dark:text-green-400 mb-1">
                <Store size={14} /> {comboActivo.empresa_nombre}
                <span className="rounded-full bg-amber-100 dark:bg-amber-900/40 px-2 py-0.5 text-[11px] font-bold text-amber-800 dark:text-amber-300">
                  CU31 · Combo Armable
                </span>
              </div>
              <h1 className="text-2xl font-bold text-gray-900 dark:text-gray-100">{comboActivo.nombre}</h1>
              {comboActivo.descripcion && (
                <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">{comboActivo.descripcion}</p>
              )}
            </div>
            <div className="text-left md:text-right shrink-0">
              <p className="text-xs text-gray-500 dark:text-gray-400">Precio fijo por {req} unidades</p>
              <p className="text-3xl font-extrabold text-brand-600 dark:text-brand-400">
                {formatearPrecio(comboActivo.precio_fijo)}
              </p>
            </div>
          </div>

          {/* Barra de progreso del cupo */}
          <div className="rounded-xl bg-gray-50 dark:bg-gray-800/70 p-4 mb-6">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-2 text-sm">
              <span className="font-semibold text-gray-800 dark:text-gray-200">
                Armando tu combo: {totalElegido} de {req} unidades seleccionadas
              </span>
              <span className={faltan === 0 ? 'font-bold text-green-600 dark:text-green-400' : 'text-amber-600 dark:text-amber-400 font-medium'}>
                {faltan === 0 ? '¡Combo completo!' : `Te faltan ${faltan} unidad(es)`}
              </span>
            </div>
            <div className="h-2.5 w-full rounded-full bg-gray-200 dark:bg-gray-700 overflow-hidden">
              <div
                className={`h-full transition-all duration-200 ${faltan === 0 ? 'bg-green-500' : 'bg-brand-500'}`}
                style={{ width: `${pctProgreso}%` }}
              />
            </div>

            {totalElegido > 0 && (
              <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="text-gray-600 dark:text-gray-400">
                  Valor individual acumulado: <strong>{formatearPrecio(calculoLocal.individual)}</strong>
                </span>
                {calculoLocal.ahorro > 0 ? (
                  <span className="inline-flex items-center gap-1 rounded-full bg-green-100 dark:bg-green-900/40 px-2.5 py-1 font-bold text-green-700 dark:text-green-300">
                    <Sparkles size={12} /> Ahorras {formatearPrecio(calculoLocal.ahorro)} ({calculoLocal.pct}%)
                  </span>
                ) : (
                  <span className="text-gray-500 dark:text-gray-400">
                    Combina productos para ver tu ahorro frente a su compra individual.
                  </span>
                )}
              </div>
            )}
          </div>

          {/* Grid de productos permitidos */}
          <h2 className="text-sm font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400 mb-3">
            Elige libremente entre los productos permitidos
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 mb-6">
            {(comboActivo.productos_detalle || []).map((prod) => {
              const qty = cantidades[prod.id] || 0;
              const sinStock = (prod.stock ?? 0) <= 0 || prod.estado !== 'ACTIVO';
              const maxAlcanzado = totalElegido >= req || qty >= (prod.stock ?? 0);
              return (
                <div
                  key={prod.id}
                  className={`flex gap-3 rounded-xl border p-3 transition ${
                    qty > 0
                      ? 'border-brand-500 bg-brand-50/40 dark:bg-brand-900/15'
                      : 'border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900'
                  } ${sinStock ? 'opacity-55' : ''}`}
                >
                  <img
                    src={prod.imagen || '/logo.png'}
                    alt={prod.nombre}
                    className="h-16 w-16 rounded-lg object-cover bg-gray-100 shrink-0"
                  />
                  <div className="flex-1 min-w-0 flex flex-col justify-between">
                    <div>
                      <p className="font-semibold text-sm text-gray-900 dark:text-gray-100 truncate">{prod.nombre}</p>
                      <p className="text-xs text-gray-500 dark:text-gray-400">
                        Normal: {formatearPrecio(prod.precio_actual)} · Stock: {prod.stock}
                      </p>
                    </div>
                    <div className="flex items-center justify-between mt-2">
                      {sinStock ? (
                        <span className="text-xs font-semibold text-red-500">Sin stock</span>
                      ) : (
                        <div className="inline-flex items-center rounded-full border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800">
                          <button
                            type="button"
                            onClick={() => cambiarCantidad(prod, -1)}
                            disabled={qty === 0}
                            className="p-1.5 text-gray-600 dark:text-gray-300 disabled:opacity-30"
                          >
                            <Minus size={14} />
                          </button>
                          <span className="w-7 text-center text-xs font-bold text-gray-900 dark:text-gray-100">
                            {qty}
                          </span>
                          <button
                            type="button"
                            onClick={() => cambiarCantidad(prod, 1)}
                            disabled={maxAlcanzado}
                            className="p-1.5 text-gray-600 dark:text-gray-300 disabled:opacity-30"
                          >
                            <Plus size={14} />
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>

          {errorArmador && (
            <p className="mb-4 rounded-lg bg-red-50 dark:bg-red-950/40 px-4 py-2.5 text-sm text-red-600 dark:text-red-400">
              {errorArmador}
            </p>
          )}
          {agregadoMsg && (
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-xl bg-green-50 dark:bg-green-950/40 border border-green-200 dark:border-green-800 px-4 py-3 text-sm text-green-700 dark:text-green-300">
              <span className="flex items-center gap-2 font-medium">
                <CheckCircle2 size={18} /> {agregadoMsg}
              </span>
              <Link to="/carrito" className="font-bold underline hover:no-underline">
                Ir al carrito
              </Link>
            </div>
          )}

          {validacion && !agregadoMsg && (
            <p className="text-xs text-gray-400 mb-2">
              Validado: ahorro {formatearPrecio(validacion.ahorro_bs)}
            </p>
          )}

          <div className="flex flex-wrap items-center justify-end gap-3">
            <button
              type="button"
              onClick={confirmarCombo}
              disabled={totalElegido !== req}
              className="inline-flex items-center gap-2 rounded-full bg-brand-600 px-6 py-3 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-40 transition"
            >
              <ShoppingCart size={18} />
              Agregar combo al carrito ({formatearPrecio(comboActivo.precio_fijo)})
            </button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-7xl px-4 py-8">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-6">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <PackagePlus className="text-brand-600 dark:text-brand-400" size={26} />
            <h1 className="text-2xl font-bold text-gray-900 dark:text-gray-100">Armar Combos</h1>
          </div>
          <p className="text-sm text-gray-500 dark:text-gray-400">
            CU31 · Elige una promoción con precio fijo y combina libremente los productos permitidos de tu tienda local.
          </p>
        </div>

        <div className="relative w-full sm:w-72">
          <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
          <input
            type="text"
            value={busqueda}
            onChange={(e) => setBusqueda(e.target.value)}
            placeholder="Buscar combo o tienda..."
            className="w-full rounded-full border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-900 pl-9 pr-4 py-2 text-sm text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-2 focus:ring-brand-500"
          />
        </div>
      </div>

      {error && <p className="text-sm text-red-600 dark:text-red-400 mb-4">{error}</p>}

      {cargando ? (
        <div className="py-16 text-center text-sm text-gray-400">Cargando combos...</div>
      ) : combos.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-gray-300 dark:border-gray-700 p-12 text-center">
          <PackagePlus size={44} className="mx-auto text-gray-300 dark:text-gray-600 mb-3" />
          <h2 className="font-semibold text-gray-800 dark:text-gray-200 mb-1">No hay combos activos todavía</h2>
          <p className="text-sm text-gray-500 dark:text-gray-400">
            Cuando las tiendas publiquen combos armables, aparecerán aquí para que combines tus productos favoritos.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">
          {combos.map((c) => (
            <div
              key={c.id}
              className="flex flex-col rounded-2xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 overflow-hidden hover:border-brand-400 hover:shadow-md transition"
            >
              <div className="relative aspect-[16/9] bg-gray-100 dark:bg-gray-800">
                <img
                  src={c.imagen_efectiva || '/logo.png'}
                  alt={c.nombre}
                  className="h-full w-full object-cover"
                />
                <span className="absolute top-3 left-3 rounded-full bg-brand-600 px-3 py-1 text-xs font-bold text-white shadow">
                  Elige {c.cantidad_requerida} unid.
                </span>
                {c.ahorro_estimado > 0 && (
                  <span className="absolute top-3 right-3 rounded-full bg-green-600 px-2.5 py-1 text-xs font-bold text-white shadow">
                    Ahorra ~{formatearPrecio(c.ahorro_estimado)}
                  </span>
                )}
              </div>
              <div className="flex-1 p-4 flex flex-col justify-between">
                <div>
                  <p className="text-xs font-semibold text-green-600 dark:text-green-400 mb-0.5">
                    {c.empresa_nombre}
                  </p>
                  <h2 className="text-lg font-bold text-gray-900 dark:text-gray-100 mb-1">{c.nombre}</h2>
                  {c.descripcion && (
                    <p className="text-xs text-gray-500 dark:text-gray-400 line-clamp-2 mb-3">{c.descripcion}</p>
                  )}
                  <p className="text-xs text-gray-500 dark:text-gray-400 mb-3">
                    {c.productos_detalle?.length || 0} productos elegibles
                  </p>
                </div>

                <div className="flex items-center justify-between pt-3 border-t border-gray-100 dark:border-gray-800">
                  <div>
                    <span className="text-[11px] text-gray-400 block">Precio fijo</span>
                    <span className="text-xl font-extrabold text-brand-600 dark:text-brand-400">
                      {formatearPrecio(c.precio_fijo)}
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => abrirArmador(c)}
                    className="rounded-full bg-brand-600 px-4 py-2 text-xs font-semibold text-white hover:bg-brand-700 transition"
                  >
                    Armar combo
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
