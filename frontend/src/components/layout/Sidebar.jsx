// frontend/src/components/layout/Sidebar.jsx
import { NavLink as RouterNavLink } from 'react-router-dom';
import LogoMark from '../auth/LogoMark';
import { useAuth } from '../../context/AuthContext';

const Icons = {
  Dashboard: () => <svg className="w-5 h-5 mr-3 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 6a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2H6a2 2 0 01-2-2V6zM14 6a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2h-2a2 2 0 01-2-2V6zM4 16a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2H6a2 2 0 01-2-2v-2zM14 16a2 2 0 012-2h2a2 2 0 012 2v2a2 2 0 01-2 2h-2a2 2 0 01-2-2v-2z" /></svg>,
  Products: () => <svg className="w-5 h-5 mr-3 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M20 7l-8-4-8 4m16 0l-8 4m8-4v10l-8 4m0-10L4 7m8 4v10M4 7v10l8 4" /></svg>,
  Sales: () => <svg className="w-5 h-5 mr-3 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 3h2l.4 2M7 13h10l4-8H5.4M7 13L5.4 5M7 13l-2.293 2.293c-.63.63-.184 1.707.707 1.707H17m0 0a2 2 0 100 4 2 2 0 000-4zm-8 2a2 2 0 11-4 0 2 2 0 014 0z" /></svg>,
  Invoices: () => <svg className="w-5 h-5 mr-3 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" /></svg>,
  Payments: () => <svg className="w-5 h-5 mr-3 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 10h18M7 15h1m4 0h1m-7 4h12a3 3 0 003-3V8a3 3 0 00-3-3H6a3 3 0 00-3 3v8a3 3 0 003 3z" /></svg>,
  Purchases: () => <svg className="w-5 h-5 mr-3 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M16 11V7a4 4 0 00-8 0v4M5 9h14l1 12H4L5 9z" /></svg>,
  Suppliers: () => <svg className="w-5 h-5 mr-3 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0zm6 3a2 2 0 11-4 0 2 2 0 014 0zM7 10a2 2 0 11-4 0 2 2 0 014 0z" /></svg>,
  Forecasting: () => <svg className="w-5 h-5 mr-3 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 7h8m0 0v8m0-8l-8 8-4-4-6 6" /></svg>,
  Reports: () => <svg className="w-5 h-5 mr-3 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" /></svg>,
  Settings: () => <svg className="w-5 h-5 mr-3 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z" /><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" /></svg>,
};

const NavLink = ({ to, icon: Icon, onNavigate, children }) => {
  const baseClasses =
    'flex items-center px-xl py-2.5 text-caption font-medium transition-colors duration-150 focus:outline-none focus:ring-2 focus:ring-inset focus:ring-on-primary';
  const activeClasses = 'bg-shade-70 text-on-primary';
  const inactiveClasses = 'text-link-cool-3 hover:text-on-primary hover:bg-surface-elevated-dark';

  return (
    <RouterNavLink
      to={to}
      end={to === '/'}
      onClick={onNavigate}
      className={({ isActive }) => `${baseClasses} ${isActive ? activeClasses : inactiveClasses}`}
    >
      <Icon />
      <span className="truncate">{children}</span>
    </RouterNavLink>
  );
};

/**
 * Sidebar component for main navigation.
 * Conforms to `nav-bar-dark` from docs/DESIGN.md.
 */
const Sidebar = ({ onNavigate, showCloseButton = false, onClose }) => {
  const { user, isAdmin } = useAuth();

  return (
    <aside className="h-full bg-canvas-night text-on-primary flex flex-col">
      <div className="px-lg pt-xl pb-lg flex-shrink-0 border-b border-hairline-dark">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5 min-w-0">
            <LogoMark variant="dark" size="sm" />
            <h2 className="font-display text-heading-sm font-medium tracking-tight truncate">
              Smart Inventory
            </h2>
          </div>
          {showCloseButton && (
            <button
              type="button"
              onClick={onClose}
              aria-label="Close navigation menu"
              className="p-1.5 rounded-md text-link-cool-3 hover:text-on-primary hover:bg-surface-elevated-dark focus:outline-none focus:ring-2 focus:ring-on-primary cursor-pointer"
            >
              <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
              </svg>
            </button>
          )}
        </div>

        {user?.organization_name && (
          <div className="mt-4 px-2.5 py-2 rounded-md bg-canvas-night-elevated border border-hairline-dark">
            <p className="text-[11px] uppercase tracking-wider text-link-cool-2 font-medium">
              Workspace
            </p>
            <p className="text-caption font-medium text-on-primary truncate mt-0.5">
              {user.organization_name}
            </p>
          </div>
        )}
      </div>

      <nav className="flex-grow overflow-y-auto py-3" aria-label="Primary navigation">
        <ul className="space-y-0.5">
          <li><NavLink to="/" icon={Icons.Dashboard} onNavigate={onNavigate}>Dashboard</NavLink></li>
          <li><NavLink to="/products" icon={Icons.Products} onNavigate={onNavigate}>Products</NavLink></li>
          <li><NavLink to="/sales" icon={Icons.Sales} onNavigate={onNavigate}>Sales</NavLink></li>
          <li><NavLink to="/sales-returns" icon={Icons.Sales} onNavigate={onNavigate}>Sales Returns</NavLink></li>
          <li><NavLink to="/invoices" icon={Icons.Invoices} onNavigate={onNavigate}>Invoices</NavLink></li>
          <li><NavLink to="/payments" icon={Icons.Payments} onNavigate={onNavigate}>Payments</NavLink></li>
          <li><NavLink to="/purchases" icon={Icons.Purchases} onNavigate={onNavigate}>Purchases</NavLink></li>
          <li><NavLink to="/purchase-returns" icon={Icons.Purchases} onNavigate={onNavigate}>Purchase Returns</NavLink></li>
          <li><NavLink to="/suppliers" icon={Icons.Suppliers} onNavigate={onNavigate}>Suppliers</NavLink></li>
          <li><NavLink to="/forecasting" icon={Icons.Forecasting} onNavigate={onNavigate}>Forecasting</NavLink></li>
          <li><NavLink to="/reports" icon={Icons.Reports} onNavigate={onNavigate}>Reports</NavLink></li>
          <li className="pt-3 mt-3 border-t border-hairline-dark">
            <NavLink to="/settings" icon={Icons.Settings} onNavigate={onNavigate}>
              {isAdmin ? 'Settings & Team' : 'Settings'}
            </NavLink>
          </li>
        </ul>
      </nav>

      <div className="px-xl py-4 mt-auto flex-shrink-0 border-t border-hairline-dark">
        <p className="text-micro text-link-cool-2">© 2026 SimSys Inc.</p>
      </div>
    </aside>
  );
};

export default Sidebar;
