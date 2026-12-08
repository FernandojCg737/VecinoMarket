import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ShoppingCart, Search, Menu as MenuIcon, X, Radio, Heart, PackagePlus, Scale, ShoppingBasket } from 'lucide-react';
import * as Icons from 'lucide-react';
import { useCart } from '../../context/CartContext';
import { useWishlist } from '../../context/WishlistContext';
import { useCatalogo } from '../../context/CatalogoContext';
import { useTheme } from '../../context/ThemeContext';
import { useAuth } from '../../context/AuthContext';
import { esComprador } from '../../utils/roles';
import ExploreMenu from './ExploreMenu';
import DepartamentoMenu from './DepartamentoMenu';
import AccountMenu from './AccountMenu';
import ThemeToggle from './ThemeToggle';
import NotificationBell from './NotificationBell';
import CurrencySelector from './CurrencySelector';

export default function Header() {
  const [query, setQuery] = useState('');
  const [menuAbierto, setMenuAbierto] = useState(false);
  const [logoError, setLogoError] = useState(false);
  const [logoOscuroError, setLogoOscuroError] = useState(false);
  const { totalItems, pedirLogin } = useCart();
  const { totalDeseados } = useWishlist();
  const { categorias } = useCatalogo();
  const { tema } = useTheme();
  const { usuario } = useAuth();
  const navigate = useNavigate();

  const usarLogoOscuro = tema === 'dark' && !logoOscuroError;

  function buscar(e) {
    e.preventDefault();
    navigate(`/productos?q=${encodeURIComponent(query)}`);
    setMenuAbierto(false);
  }

  const campoBusqueda = (
    <input
      type="text"
      value={query}
      onChange={(e) => setQuery(e.target.value)}
      placeholder="Busca productos, tiendas o categorías..."
      className="flex-1 min-w-0 bg-transparent px-4 py-2 text-sm text-gray-800 dark:text-gray-100 placeholder:text-gray-400 dark:placeholder:text-gray-500 focus:outline-none"
    />
  );

  const botonBuscar = (
    <button
      type="submit"
      className="m-1 grid h-8 w-8 shrink-0 place-items-center rounded-full bg-brand-500 text-white hover:bg-brand-600 transition-colors"
      aria-label="Buscar"
    >
      <Search size={16} />
    </button>
  );

  return (
    <header className="sticky top-0 z-40 w-full bg-white dark:bg-gray-900 text-gray-800 dark:text-gray-100 shadow-sm dark:shadow-none dark:border-b dark:border-gray-800">
      <div className="mx-auto max-w-7xl px-3 sm:px-4 py-2.5 sm:py-3">
        <div className="flex items-center gap-1.5 sm:gap-2.5 min-w-0">
          <button
            className="md:hidden shrink-0 p-1 text-gray-700 dark:text-gray-300"
            onClick={() => setMenuAbierto((v) => !v)}
            aria-label="Abrir menú"
          >
            {menuAbierto ? <X size={22} /> : <MenuIcon size={22} />}
          </button>

          <Link to="/" className="flex items-center shrink-0 min-w-0">
            {logoError ? (
              <span className="text-sm sm:text-lg md:text-xl font-extrabold text-brand-600">VecinoMarket</span>
            ) : usarLogoOscuro ? (
              <img
                src="/logo-dark.png"
                alt="VecinoMarket"
                className="w-[78px] sm:w-32 lg:w-40 h-auto object-contain"
                onError={() => setLogoOscuroError(true)}
              />
            ) : (
              <span className="dark:bg-white dark:rounded-lg dark:px-1.5 dark:py-0.5 flex items-center">
                <img
                  src="/logo.png"
                  alt="VecinoMarket"
                  className="w-[78px] sm:w-32 lg:w-40 h-auto object-contain"
                  onError={() => setLogoError(true)}
                />
              </span>
            )}
          </Link>

          <div className="hidden md:block shrink-0">
            <ExploreMenu />
          </div>

          <Link
            to="/live"
            className="hidden md:flex shrink-0 items-center gap-1 rounded-full bg-red-600 px-2.5 py-1.5 text-xs font-bold text-white hover:bg-red-700"
          >
            <Radio size={14} className="animate-pulse" /> LIVE
          </Link>

          <Link
            to="/combos"
            className="hidden lg:flex shrink-0 items-center gap-1 rounded-full bg-amber-100 dark:bg-amber-900/40 px-3 py-1.5 text-xs font-semibold text-amber-800 dark:text-amber-300 hover:bg-amber-200 dark:hover:bg-amber-900/60"
            title="CU31: Armar Combos"
          >
            <PackagePlus size={14} /> Combos
          </Link>

          <Link
            to="/comparar"
            className="hidden lg:flex shrink-0 items-center gap-1 rounded-full bg-emerald-100 dark:bg-emerald-900/40 px-3 py-1.5 text-xs font-semibold text-emerald-800 dark:text-emerald-300 hover:bg-emerald-200 dark:hover:bg-emerald-900/60"
            title="CU32: Comparar Precios y Canasta del Barrio"
          >
            <Scale size={14} /> Comparar
          </Link>

          {/* Buscador desktop */}
          <form
            onSubmit={buscar}
            className="hidden md:flex flex-1 min-w-0 items-center rounded-full border border-gray-200 dark:border-gray-700 bg-gray-100 dark:bg-gray-800 focus-within:ring-2 focus-within:ring-brand-300 focus-within:bg-white dark:focus-within:bg-gray-800 transition-colors"
          >
            {campoBusqueda}
            {botonBuscar}
          </form>

          <div className="flex-1 md:hidden" />

          {/* Controles desktop */}
          <div className="hidden md:flex items-center shrink-0 text-sm">
            <DepartamentoMenu />
            <div className="mx-1 h-6 w-px bg-gray-200 dark:bg-gray-700" />
            <AccountMenu />
            {usuario && <NotificationBell />}
            <ThemeToggle />
            <Link
              to="/favoritos"
              className="relative ml-1 flex items-center gap-1.5 rounded-full p-2 text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-800"
              aria-label="Lista de deseos"
              title="Lista de deseos"
            >
              <Heart size={21} />
              {usuario && esComprador(usuario) && totalDeseados > 0 && (
                <span className="absolute -top-1 -right-1 grid h-5 w-5 place-items-center rounded-full bg-rose-500 text-[11px] font-bold text-white">
                  {totalDeseados}
                </span>
              )}
            </Link>
            <button
              type="button"
              onClick={() => {
                if (!usuario || !esComprador(usuario)) {
                  pedirLogin('Para acceder a tu carrito de compras, debes iniciar sesión con una cuenta de comprador.');
                } else {
                  navigate('/carrito');
                }
              }}
              className="relative ml-1 flex items-center gap-1.5 rounded-full p-2 text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-800"
              aria-label="Carrito de compras"
            >
              <ShoppingCart size={21} />
              {usuario && esComprador(usuario) && totalItems > 0 && (
                <span className="absolute -top-1 -right-1 grid h-5 w-5 place-items-center rounded-full bg-gray-900 dark:bg-brand-500 text-[11px] font-bold text-white">
                  {totalItems}
                </span>
              )}
            </button>
            <CurrencySelector className="ml-1.5" />
          </div>

          {/* Controles compactos mobile: ajustados para nunca desbordar en 320px-430px */}
          <div className="flex md:hidden items-center gap-0.5 shrink-0 text-gray-700 dark:text-gray-300">
            <Link
              to="/live"
              aria-label="Live"
              className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-red-600 text-white hover:bg-red-700"
            >
              <Radio size={13} className="animate-pulse" />
            </Link>
            <AccountMenu />
            {usuario && <NotificationBell />}
            <ThemeToggle />
            <Link
              to="/favoritos"
              className="relative grid h-8 w-8 place-items-center rounded-full text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-800"
              aria-label="Lista de deseos"
              title="Lista de deseos"
            >
              <Heart size={19} />
              {usuario && esComprador(usuario) && totalDeseados > 0 && (
                <span className="absolute top-0 right-0 grid h-4 w-4 place-items-center rounded-full bg-rose-500 text-[10px] font-bold text-white">
                  {totalDeseados}
                </span>
              )}
            </Link>
            <button
              type="button"
              onClick={() => {
                if (!usuario || !esComprador(usuario)) {
                  pedirLogin('Para acceder a tu carrito de compras, debes iniciar sesión con una cuenta de comprador.');
                } else {
                  navigate('/carrito');
                }
              }}
              className="relative grid h-8 w-8 place-items-center rounded-full hover:bg-gray-100 dark:hover:bg-gray-800"
              aria-label="Carrito de compras"
            >
              <ShoppingCart size={19} />
              {usuario && esComprador(usuario) && totalItems > 0 && (
                <span className="absolute top-0 right-0 grid h-4 w-4 place-items-center rounded-full bg-gray-900 dark:bg-brand-500 text-[10px] font-bold text-white">
                  {totalItems}
                </span>
              )}
            </button>
          </div>
        </div>

        {/* Buscador mobile */}
        <form
          onSubmit={buscar}
          className="mt-2.5 md:hidden flex items-center rounded-full border border-gray-200 dark:border-gray-700 bg-gray-100 dark:bg-gray-800 focus-within:ring-2 focus-within:ring-brand-300 focus-within:bg-white dark:focus-within:bg-gray-800 transition-colors"
        >
          {campoBusqueda}
          {botonBuscar}
        </form>

        {/* Accesos rápidos CU31 y CU32 visibles siempre en móvil y tablet (< lg) */}
        <div className="mt-2 flex lg:hidden items-center gap-1.5 overflow-x-auto pb-0.5">
          <Link
            to="/combos"
            className="inline-flex shrink-0 items-center gap-1 rounded-full bg-amber-100 dark:bg-amber-900/40 px-3 py-1 text-xs font-semibold text-amber-800 dark:text-amber-300 hover:bg-amber-200"
          >
            <PackagePlus size={13} /> Armar Combos
          </Link>
          <Link
            to="/comparar"
            className="inline-flex shrink-0 items-center gap-1 rounded-full bg-emerald-100 dark:bg-emerald-900/40 px-3 py-1 text-xs font-semibold text-emerald-800 dark:text-emerald-300 hover:bg-emerald-200"
          >
            <Scale size={13} /> Comparar Precios
          </Link>
          <Link
            to="/canasta-barrio"
            className="inline-flex shrink-0 items-center gap-1 rounded-full bg-brand-50 dark:bg-brand-900/30 border border-brand-200 dark:border-brand-800 px-3 py-1 text-xs font-semibold text-brand-700 dark:text-brand-300"
          >
            <ShoppingBasket size={13} /> Canasta del Barrio
          </Link>
          <div className="md:hidden shrink-0 ml-auto">
            <CurrencySelector className="px-2 py-1 text-[11px]" />
          </div>
        </div>
      </div>

      {menuAbierto && (
        <div className="md:hidden border-t border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 px-4 py-3 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-gray-100 dark:border-gray-800">
            <span className="text-xs font-semibold uppercase text-gray-400 dark:text-gray-500">Ubicación y Moneda</span>
            <div className="flex items-center gap-2">
              <DepartamentoMenu />
              <CurrencySelector />
            </div>
          </div>

          <div>
            <p className="mb-2 text-xs font-semibold uppercase text-gray-400 dark:text-gray-500">Herramientas de ahorro</p>
            <div className="grid grid-cols-2 gap-2 text-xs font-semibold">
              <Link
                to="/combos"
                onClick={() => setMenuAbierto(false)}
                className="flex items-center gap-1.5 rounded-lg bg-amber-50 dark:bg-amber-900/30 p-2.5 text-amber-800 dark:text-amber-300"
              >
                <PackagePlus size={15} /> Armar Combos
              </Link>
              <Link
                to="/comparar"
                onClick={() => setMenuAbierto(false)}
                className="flex items-center gap-1.5 rounded-lg bg-emerald-50 dark:bg-emerald-900/30 p-2.5 text-emerald-800 dark:text-emerald-300"
              >
                <Scale size={15} /> Comparar Precios
              </Link>
              <Link
                to="/canasta-barrio"
                onClick={() => setMenuAbierto(false)}
                className="col-span-2 flex items-center gap-1.5 rounded-lg bg-brand-50 dark:bg-brand-900/30 p-2.5 text-brand-700 dark:text-brand-300"
              >
                <ShoppingBasket size={15} /> Canasta del Barrio
              </Link>
            </div>
          </div>

          <div>
            <p className="mb-2 text-xs font-semibold uppercase text-gray-400 dark:text-gray-500">Categorías</p>
            <div className="grid grid-cols-2 gap-2 text-sm text-gray-700 dark:text-gray-300">
              {categorias.map((cat) => {
                const Icono = Icons[cat.icono] || Icons.Package;
                return (
                  <Link
                    key={cat.id}
                    to={`/productos?categoria=${cat.id}`}
                    onClick={() => setMenuAbierto(false)}
                    className="flex items-center gap-1.5 truncate"
                  >
                    <Icono size={16} className="text-brand-600 shrink-0" />
                    <span className="truncate">{cat.nombre}</span>
                  </Link>
                );
              })}
            </div>
          </div>
        </div>
      )}
    </header>
  );
}
