import { useEffect, useState } from 'react';
import { Navigate } from 'react-router-dom';
import { PackagePlus, Plus, Trash2, Edit2 } from 'lucide-react';
import API from '../../api/axios';
import { useAuth } from '../../context/AuthContext';
import { esEmpresaOEmpleado } from '../../utils/roles';

const VACIO = {
  nombre: '',
  descripcion: '',
  precio_fijo: '',
  cantidad_requerida: 3,
  imagen_url: '',
  estado: 'ACTIVA',
  productos: [],
};

const ESTADOS = [
  { value: 'ACTIVA', label: 'Activo' },
  { value: 'INACTIVA', label: 'Inactivo' },
  { value: 'FINALIZADA', label: 'Finalizado' },
];

export default function MisCombos() {
  const { usuario, cargando: cargandoAuth } = useAuth();
  const [combos, setCombos] = useState([]);
  const [productos, setProductos] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [sinPermiso, setSinPermiso] = useState(false);
  const [error, setError] = useState('');

  const [mostrarForm, setMostrarForm] = useState(false);
  const [editId, setEditId] = useState(null);
  const [form, setForm] = useState(VACIO);
  const [guardando, setGuardando] = useState(false);
  const [errorForm, setErrorForm] = useState('');

  function cargarCombos() {
    setCargando(true);
    return API.get('promociones/mis-combos/')
      .then((res) => {
        setCombos(Array.isArray(res.data) ? res.data : []);
        setError('');
      })
      .catch((err) => {
        if (err?.response?.status === 403) setSinPermiso(true);
        else setError('No se pudieron cargar tus combos.');
      })
      .finally(() => setCargando(false));
  }

  useEffect(() => {
    if (!usuario || !esEmpresaOEmpleado(usuario)) return;
    cargarCombos();
    API.get('catalogo/mis-productos/')
      .then((res) => setProductos(Array.isArray(res.data) ? res.data : res.data?.results || []))
      .catch(() => {});
  }, [usuario]);

  if (cargandoAuth) return null;
  if (!usuario) return <Navigate to="/login?next=/mi-empresa/combos" replace />;
  if (!esEmpresaOEmpleado(usuario)) return <Navigate to="/" replace />;

  if (!cargando && sinPermiso) {
    return (
      <div className="mx-auto max-w-2xl px-4 py-16 text-center">
        <PackagePlus className="mx-auto mb-3 text-gray-300 dark:text-gray-600" size={40} />
        <h1 className="text-lg font-semibold text-gray-900 dark:text-gray-100 mb-1">Sin acceso</h1>
        <p className="text-sm text-gray-500 dark:text-gray-400">
          No tienes el permiso &quot;gestionar_promociones&quot; para administrar los combos de tu empresa.
        </p>
      </div>
    );
  }

  function abrirNuevo() {
    setEditId(null);
    setForm(VACIO);
    setErrorForm('');
    setMostrarForm(true);
  }

  function abrirEditar(c) {
    setEditId(c.id);
    setForm({
      nombre: c.nombre || '',
      descripcion: c.descripcion || '',
      precio_fijo: c.precio_fijo || '',
      cantidad_requerida: c.cantidad_requerida || 2,
      imagen_url: c.imagen_url || '',
      estado: c.estado || 'ACTIVA',
      productos: c.productos || [],
    });
    setErrorForm('');
    setMostrarForm(true);
  }

  function toggleProducto(id) {
    setForm((prev) => ({
      ...prev,
      productos: prev.productos.includes(id)
        ? prev.productos.filter((p) => p !== id)
        : [...prev.productos, id],
    }));
  }

  async function guardar(e) {
    e.preventDefault();
    setGuardando(true);
    setErrorForm('');
    try {
      if (editId) {
        await API.patch(`promociones/mis-combos/${editId}/`, form);
      } else {
        await API.post('promociones/mis-combos/', form);
      }
      setMostrarForm(false);
      await cargarCombos();
    } catch (err) {
      const data = err?.response?.data;
      setErrorForm(
        data?.productos?.[0] || data?.precio_fijo?.[0] || data?.cantidad_requerida?.[0] || data?.detail || 'No se pudo guardar el combo.'
      );
    } finally {
      setGuardando(false);
    }
  }

  async function cambiarEstado(combo, nuevoEstado) {
    try {
      const { data } = await API.patch(`promociones/mis-combos/${combo.id}/`, { estado: nuevoEstado });
      setCombos((prev) => prev.map((c) => (c.id === combo.id ? data : c)));
    } catch {
      setError('No se pudo actualizar el estado del combo.');
    }
  }

  async function eliminar(combo) {
    if (!window.confirm(`¿Eliminar el combo "${combo.nombre}"?`)) return;
    try {
      await API.delete(`promociones/mis-combos/${combo.id}/`);
      await cargarCombos();
    } catch {
      setError('No se pudo eliminar el combo.');
    }
  }

  return (
    <div className="mx-auto max-w-5xl px-4 py-8">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-2">
        <div className="flex items-center gap-2">
          <PackagePlus className="text-brand-600 dark:text-brand-400" size={24} />
          <h1 className="text-2xl font-bold text-gray-900 dark:text-gray-100">Mis Combos Armables</h1>
        </div>
        <button
          onClick={abrirNuevo}
          className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700"
        >
          <Plus size={16} /> Nuevo combo
        </button>
      </div>
      <p className="text-sm text-gray-500 dark:text-gray-400 mb-6">
        CU31 · Crea combos con precio fijo y cupo exacto (ej. &quot;Elige 10 panes por Bs 8&quot; o &quot;3 prendas por Bs 50&quot;). Al venderse, se descuenta el stock real de cada producto elegido.
      </p>

      {error && <p className="text-sm text-red-600 dark:text-red-400 mb-4">{error}</p>}

      {mostrarForm && (
        <form onSubmit={guardar} className="mb-8 rounded-2xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-6 space-y-4">
          <h2 className="font-bold text-lg text-gray-900 dark:text-gray-100">
            {editId ? 'Editar combo' : 'Crear nuevo combo'}
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="md:col-span-2">
              <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">Nombre del combo</label>
              <input
                required
                value={form.nombre}
                onChange={(e) => setForm({ ...form, nombre: e.target.value })}
                placeholder="Ej. Bolsa de 10 Panes a elección"
                className="w-full rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 px-3 py-2 text-sm text-gray-900 dark:text-gray-100"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">Cupo (unidades a elegir)</label>
              <input
                type="number"
                min={2}
                required
                value={form.cantidad_requerida}
                onChange={(e) => setForm({ ...form, cantidad_requerida: Number(e.target.value) })}
                className="w-full rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 px-3 py-2 text-sm text-gray-900 dark:text-gray-100"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">Precio fijo del combo (Bs)</label>
              <input
                type="number"
                step="0.01"
                min="0.5"
                required
                value={form.precio_fijo}
                onChange={(e) => setForm({ ...form, precio_fijo: e.target.value })}
                placeholder="20.00"
                className="w-full rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 px-3 py-2 text-sm text-gray-900 dark:text-gray-100"
              />
            </div>
            <div className="md:col-span-2">
              <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">Descripción (opcional)</label>
              <input
                value={form.descripcion}
                onChange={(e) => setForm({ ...form, descripcion: e.target.value })}
                placeholder="Combina los sabores o prendas participantes como prefieras"
                className="w-full rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 px-3 py-2 text-sm text-gray-900 dark:text-gray-100"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-2">
              Productos que participan en el combo ({form.productos.length} seleccionados)
            </label>
            {productos.length === 0 ? (
              <p className="text-xs text-gray-400">No tienes productos registrados todavía.</p>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2 max-h-56 overflow-y-auto rounded-lg border border-gray-200 dark:border-gray-800 p-3">
                {productos.map((p) => {
                  const marcado = form.productos.includes(p.id);
                  return (
                    <label
                      key={p.id}
                      className={`flex items-center gap-2 rounded-lg p-2 cursor-pointer text-xs border ${
                        marcado
                          ? 'border-brand-500 bg-brand-50/50 dark:bg-brand-900/20'
                          : 'border-transparent hover:bg-gray-50 dark:hover:bg-gray-800'
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={marcado}
                        onChange={() => toggleProducto(p.id)}
                        className="accent-brand-600"
                      />
                      <span className="truncate font-medium text-gray-800 dark:text-gray-200">{p.nombre}</span>
                      <span className="ml-auto text-gray-400 shrink-0">Bs {p.precio}</span>
                    </label>
                  );
                })}
              </div>
            )}
          </div>

          {errorForm && <p className="text-sm text-red-600 dark:text-red-400">{errorForm}</p>}

          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setMostrarForm(false)}
              className="rounded-lg border border-gray-300 dark:border-gray-700 px-4 py-2 text-sm text-gray-700 dark:text-gray-300"
            >
              Cancelar
            </button>
            <button
              type="submit"
              disabled={guardando}
              className="rounded-lg bg-brand-600 px-5 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
            >
              {guardando ? 'Guardando...' : 'Guardar combo'}
            </button>
          </div>
        </form>
      )}

      {cargando ? (
        <p className="text-sm text-gray-400">Cargando...</p>
      ) : combos.length === 0 ? (
        <div className="rounded-xl border border-dashed border-gray-300 dark:border-gray-700 p-10 text-center text-sm text-gray-500">
          Todavía no creaste combos armables. Haz clic en &quot;Nuevo combo&quot; para publicar uno.
        </div>
      ) : (
        <div className="space-y-3">
          {combos.map((c) => (
            <div key={c.id} className="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div>
                <div className="flex items-center gap-2 mb-1">
                  <h3 className="font-bold text-gray-900 dark:text-gray-100">{c.nombre}</h3>
                  <span className="rounded-full bg-brand-50 dark:bg-brand-900/30 px-2.5 py-0.5 text-xs font-bold text-brand-700 dark:text-brand-300">
                    {c.cantidad_requerida} unid. × Bs {c.precio_fijo}
                  </span>
                </div>
                {c.descripcion && <p className="text-xs text-gray-500 dark:text-gray-400 mb-1">{c.descripcion}</p>}
                <p className="text-xs text-gray-500 dark:text-gray-400">
                  Participan: {(c.productos_detalle || []).map((p) => p.nombre).join(', ') || 'Sin productos'}
                </p>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <select
                  value={c.estado}
                  onChange={(e) => cambiarEstado(c, e.target.value)}
                  className="rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 px-2.5 py-1.5 text-xs text-gray-700 dark:text-gray-200"
                >
                  {ESTADOS.map((es) => (
                    <option key={es.value} value={es.value}>{es.label}</option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={() => abrirEditar(c)}
                  className="p-2 rounded-lg border border-gray-200 dark:border-gray-700 text-gray-600 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-800"
                  title="Editar"
                >
                  <Edit2 size={15} />
                </button>
                <button
                  type="button"
                  onClick={() => eliminar(c)}
                  className="p-2 rounded-lg border border-gray-200 dark:border-gray-700 text-red-500 hover:bg-red-50 dark:hover:bg-red-950/30"
                  title="Eliminar"
                >
                  <Trash2 size={15} />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
