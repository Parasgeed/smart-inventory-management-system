// frontend/src/components/layout/AppLayout.jsx
import { useEffect, useState } from 'react';
import { Navigate, Outlet, useLocation } from 'react-router-dom';
import Sidebar from './Sidebar';
import Header from './Header';
import DemoBanner from './DemoBanner';
import DemoToast from '../common/DemoToast';
import { useAuth } from '../../context/AuthContext';

/**
 * Main application layout container.
 * Uses a fixed flex layout on desktop with a slide-over drawer on mobile/tablet.
 */
const AppLayout = () => {
  const { isAuthenticated, isLoading, isDemo } = useAuth();
  const location = useLocation();
  const [openForPath, setOpenForPath] = useState(null);
  const mobileMenuOpen = openForPath === location.pathname;

  // Close mobile drawer on Escape
  useEffect(() => {
    if (!mobileMenuOpen) return;
    const handleKeyDown = (event) => {
      if (event.key === 'Escape') {
        setOpenForPath(null);
      }
    };
    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [mobileMenuOpen]);

  if (isLoading) {
    return (
      <div className="h-screen w-screen flex items-center justify-center bg-canvas-cream" role="status">
        <div className="flex flex-col items-center gap-3 text-shade-60">
          <svg className="animate-spin h-8 w-8 text-ink" fill="none" viewBox="0 0 24 24" aria-hidden="true">
            <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
            <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
          </svg>
          <span className="text-caption">Restoring your session...</span>
        </div>
      </div>
    );
  }

  if (!isAuthenticated) {
    const returnTo = `${location.pathname}${location.search}`;
    return (
      <Navigate
        to={`/login?next=${encodeURIComponent(returnTo)}`}
        state={{ from: location }}
        replace
      />
    );
  }

  return (
    <div className="h-screen w-screen flex overflow-hidden bg-canvas-cream">
      {/* Desktop Fixed Sidebar */}
      <div className="hidden lg:block w-[240px] flex-shrink-0 h-full border-r border-hairline-dark z-20">
        <Sidebar />
      </div>

      {/* Mobile / Tablet Slide-over Drawer */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-40 lg:hidden flex" role="dialog" aria-modal="true" aria-label="Navigation menu">
          <div
            className="fixed inset-0 bg-black/50 backdrop-blur-[1px]"
            onClick={() => setOpenForPath(null)}
            aria-hidden="true"
          />
          <div className="relative w-[260px] max-w-[82vw] h-full z-50 shadow-2xl">
            <Sidebar onNavigate={() => setOpenForPath(null)} showCloseButton onClose={() => setOpenForPath(null)} />
          </div>
        </div>
      )}

      {/* Main Content Area: DemoBanner + Header pinned at top, Main scrolls */}
      <div className="flex-1 min-w-0 flex flex-col h-full overflow-hidden">
        {isDemo && <DemoBanner />}
        <Header
          mobileMenuOpen={mobileMenuOpen}
          onToggleMobileMenu={() =>
            setOpenForPath((prev) => (prev === location.pathname ? null : location.pathname))
          }
        />
        <main className="flex-1 overflow-y-auto p-4 sm:p-6 lg:p-8">
          <Outlet />
        </main>
      </div>

      <DemoToast />
    </div>
  );
};

export default AppLayout;
