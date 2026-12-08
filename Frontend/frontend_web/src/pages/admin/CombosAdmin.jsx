import { useEffect, useState } from 'react';
import { Navigate } from 'react-router-dom';
import { PackagePlus, Trash2 } from 'lucide-react';
import API from '../../api/axios';
import { useAuth } from '../../context/AuthContext';
import { esStaff } from '../../utils/roles';

export default function CombosAdmin() {
  const { usuario, cargando: cargandoAuth } = useAuth();
  const [combos, setCombos] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState('');

  function cargar() {
    setCargando(true);
    API.get('promociones/admin/combos/')
      .then((res) => {
        setCombos(Array.isArray(res.data) ? res.data : []);
        setError('');
      })
      .catch(() => setError('No se pudo cargar la lista de combos.'))
      .finally(() => setCargando(false));
  }

  useEffect(() => {
    if (!usuario || !esStaff(usuario)) return;
    cargar();
  }, [usuario]);

  if (cargandoAuth) return null;
  if (!usuario) return <Navigate to="/login?next=/admin/combos" replace />;
  if (!esStaff(usuario)) return <Navigate to="/" replace />;

  async function cambiarEstado(combo, estado) {
    try {
      const { data } = await API.patch(`promociones/admin/combos/${combo.id}/`, { estado });
      setCombos((prev) => prev.map((c) => (c.id === combo.id ? data : c)));
    } catch {
      setError('No se pudo cambiar el estado del combo.');
    }
  }

  async function eliminar(combo) {
    if (!window.confirm(`¿Desactivar el combo "${combo.nombre}"?`)) return;
    try {
      await API.delete(`promociones/admin/combos/${combo.id}/`);
      cargar();
    } catch {
      setError('No se pudo desactivar el combo.');
    }
  }

  return (
    <div className="mx-auto max-w-6xl px-4 py-8">
      <div className="flex items-center gap-2 mb-1">
        <PackagePlus className="text-brand-600 dark:text-brand-400" size={24} />
        <h1 className="text-2xl font-bold text-gray-900 dark:text-gray-100">Combos Armables de Empresas</h1>
      </div>
      <p className="text-sm text-gray-500 dark:text-gray-400 mb-6">
        CU31 · Supervisión multi-tenant de combos armables publicados por los emprendimientos.
      </p>

      {error && <p className="text-sm text-red-600 mb-4">{error}</p>}

      {cargando ? (
        <p className="text-sm text-gray-400">Cargando...</p>
      ) : combos.length === 0 ? (
        <p className="text-sm text-gray-500">No hay combos registrados aún.</p>
      ) : (
        <div className="space-y-3">
          {combos.map((c) => (
            <div key={c.id} className="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-4 flex flex-wrap items-center justify-between gap-4">
              <div>
                <p className="text-xs font-semibold text-green-600 dark:text-green-400">{c.empresa_nombre}</p>
                <h3 className="font-bold text-gray-900 dark:text-gray-100">{c.nombre}</h3>
                <p className="text-xs text-gray-500 dark:text-gray-400">
                  Cupo: {c.cantidad_requerida} unid. · Precio fijo: Bs {c.precio_fijo} · Productos: {(c.productos_detalle || []).map((p) => p.nombre).join(', ')}
                </p>
              </div>
              <div className="flex items-center gap-2">
                <select
                  value={c.estado}
                  onChange={(e) => cambiarEstado(c, e.target.value)}
                  className="rounded-lg border border-gray-300 dark:border-gray-700 bg-white dark:bg-gray-800 px-2.5 py-1.5 text-xs"
                >
                  <option value="ACTIVA">Activo</option>
                  <option value="INACTIVA">Inactivo</option>
                  <option value="FINALIZADA">Finalizado</option>
                </select>
                <button
                  type="button"
                  onClick={() => eliminar(c)}
                  className="p-2 rounded-lg border border-gray-200 dark:border-gray-700 text-red-500 hover:bg-red-50 dark:hover:bg-red-950/30"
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
