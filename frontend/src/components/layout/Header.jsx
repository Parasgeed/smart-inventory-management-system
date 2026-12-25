// frontend/src/components/layout/Header.jsx
import { useState, useEffect, useRef } from 'react';
import { Link, useNavigate, useLocation } from 'react-router-dom';
import client from '../../api/client';
import NotificationBell from '../notifications/NotificationBell';
import { useAuth } from '../../context/AuthContext';

/**
 * Header component for the main content area.
 * Displays mobile drawer trigger, page title, global search, notifications,
 * and an accessible user profile dropdown.
 */
const Header = ({ mobileMenuOpen = false, onToggleMobileMenu }) => {
  const navigate = useNavigate();
  const location = useLocation();
  const { user, logout, isAdmin } = useAuth();

  const searchRef = useRef(null);
  const profileRef = useRef(null);

  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState([]);
  const [isSearching, setIsSearching] = useState(false);
  const [showSearchDropdown, setShowSearchDropdown] = useState(false);
  const [showProfileMenu, setShowProfileMenu] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);

  const displayName = user?.full_name || user?.username || 'Account';
  const initial = displayName.charAt(0).toUpperCase();
  const roleLabel = user?.role_name || 'Member';

  const handleLogout = async () => {
    setLoggingOut(true);
    setShowProfileMenu(false);
    await logout();
    navigate('/login', { replace: true });
  };

  const getPageTitle = () => {
    const { pathname } = location;
    if (pathname === '/') return 'Dashboard';
    if (pathname === '/products') return 'Products';
    if (pathname === '/sales') return 'Sales';
    if (pathname === '/sales-returns') return 'Sales Returns';
    if (pathname === '/purchases') return 'Purchases';
    if (pathname === '/purchase-returns') return 'Purchase Returns';
    if (pathname === '/suppliers') return 'Suppliers';
    if (pathname === '/invoices') return 'Invoices';
    if (pathname.startsWith('/invoices/')) return 'Invoice Details';
    if (pathname === '/payments') return 'Payments';
    if (pathname === '/forecasting') return 'Forecasting';
    if (pathname === '/reports') return 'Reports';
    if (pathname === '/settings') return 'Settings';
    return 'Smart Inventory';
  };

  useEffect(() => {
    const handleClickOutside = (event) => {
      if (searchRef.current && !searchRef.current.contains(event.target)) {
        setShowSearchDropdown(false);
      }
      if (profileRef.current && !profileRef.current.contains(event.target)) {
        setShowProfileMenu(false);
      }
    };
    const handleKeyDown = (event) => {
      if (event.key === 'Escape') {
        setShowSearchDropdown(false);
        setShowProfileMenu(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, []);

  useEffect(() => {
    const fetchSearchResults = async () => {
      if (searchQuery.trim().length < 2) {
        setSearchResults([]);
        setShowSearchDropdown(false);
        return;
      }

      setIsSearching(true);
      try {
        const response = await client.get(`/search?q=${encodeURIComponent(searchQuery)}`);
        setSearchResults(response.data.results || []);
        setShowSearchDropdown(true);
      } catch {
        setSearchResults([]);
      } finally {
        setIsSearching(false);
      }
    };

    const timer = setTimeout(fetchSearchResults, 300);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  const handleResultClick = (link) => {
    setShowSearchDropdown(false);
    setSearchQuery('');
    navigate(link);
  };

  return (
    <header className="bg-canvas-light sticky top-0 z-10 flex-shrink-0 border-b border-hairline-light">
      <div className="flex items-center justify-between gap-3 h-16 lg:h-20 px-4 sm:px-6 lg:px-xl">
        <div className="flex items-center gap-3 min-w-0">
          {/* Mobile Hamburger Trigger */}
          <button
            type="button"
            onClick={onToggleMobileMenu}
            aria-label={mobileMenuOpen ? 'Close navigation menu' : 'Open navigation menu'}
            aria-expanded={mobileMenuOpen}
            className="lg:hidden inline-flex items-center justify-center w-10 h-10 rounded-md border border-hairline-light text-ink hover:bg-canvas-cream focus:outline-none focus:ring-2 focus:ring-ink cursor-pointer flex-shrink-0"
          >
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 6h16M4 12h16M4 18h16" />
            </svg>
          </button>

          <h1 className="font-display text-heading-md lg:text-heading-lg font-normal text-ink truncate">
            {getPageTitle()}
          </h1>
        </div>

        {/* Global Search Bar */}
        <div className="hidden md:block flex-grow max-w-md mx-4 relative" ref={searchRef}>
          <div className="relative">
            <label htmlFor="global-search" className="sr-only">
              Search products, orders, and customers
            </label>
            <input
              id="global-search"
              type="text"
              placeholder="Search products, orders, customers..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              onFocus={() => {
                if (searchQuery.trim().length >= 2) setShowSearchDropdown(true);
              }}
              className="w-full pl-10 pr-9 py-2 border border-hairline-light rounded-md bg-canvas-cream text-ink placeholder-shade-50 focus:outline-none focus:ring-2 focus:ring-ink text-caption transition-colors"
            />
            <div className="absolute left-3 top-2.5 text-shade-50 pointer-events-none" aria-hidden="true">
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
              </svg>
            </div>
            {isSearching && (
              <div className="absolute right-3 top-2.5" aria-hidden="true">
                <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-primary"></div>
              </div>
            )}
          </div>

          {/* Search Dropdown */}
          {showSearchDropdown && searchQuery.trim().length >= 2 && (
            <div className="absolute mt-1 w-full bg-canvas-light border border-hairline-light rounded-lg shadow-lg max-h-96 overflow-y-auto z-50">
              {searchResults.length === 0 && !isSearching ? (
                <div className="p-4 text-center text-shade-60 text-caption">
                  No results found for "{searchQuery}"
                </div>
              ) : (
                <ul className="py-1.5 divide-y divide-hairline-light/60">
                  {searchResults.map((result) => (
                    <li key={`${result.type}-${result.id}`}>
                      <button
                        type="button"
                        className="w-full text-left px-4 py-2.5 hover:bg-canvas-cream cursor-pointer flex flex-col transition-colors"
                        onClick={() => handleResultClick(result.link)}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-medium text-caption text-ink truncate">{result.title}</span>
                          <span className="text-[11px] px-2 py-0.5 rounded-full bg-shade-10 text-shade-70 uppercase tracking-wider flex-shrink-0">
                            {result.type.replace('_', ' ')}
                          </span>
                        </div>
                        {result.subtitle && (
                          <span className="text-micro text-shade-60 mt-0.5 truncate">{result.subtitle}</span>
                        )}
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>

        {/* Right Actions: Notifications + User Profile Dropdown */}
        <div className="flex items-center gap-2 sm:gap-3 flex-shrink-0">
          <NotificationBell />

          <div className="relative" ref={profileRef}>
            <button
              type="button"
              id="user-profile-menu-btn"
              onClick={() => setShowProfileMenu((prev) => !prev)}
              aria-haspopup="menu"
              aria-expanded={showProfileMenu}
              aria-label="Open account menu"
              className="flex items-center gap-2.5 pl-1.5 pr-2.5 py-1.5 rounded-full border border-hairline-light bg-canvas-light hover:bg-canvas-cream focus:outline-none focus:ring-2 focus:ring-ink transition-colors cursor-pointer"
            >
              <span className="w-8 h-8 bg-aloe-10 rounded-full flex items-center justify-center text-caption font-semibold text-ink flex-shrink-0">
                {initial}
              </span>
              <span className="hidden sm:flex flex-col items-start text-left max-w-[140px]">
                <span className="text-caption font-semibold text-ink leading-tight truncate w-full">
                  {displayName}
                </span>
                <span className="text-[11px] text-shade-60 leading-tight capitalize truncate w-full">
                  {roleLabel}
                </span>
              </span>
              <svg
                className={`w-4 h-4 text-shade-60 transition-transform ${showProfileMenu ? 'rotate-180' : ''}`}
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
                aria-hidden="true"
              >
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
              </svg>
            </button>

            {showProfileMenu && (
              <div
                role="menu"
                aria-labelledby="user-profile-menu-btn"
                className="absolute right-0 mt-2 w-72 bg-canvas-light rounded-xl border border-hairline-light shadow-[0_12px_32px_rgba(0,0,0,0.12)] py-2 z-50 animate-fadeIn"
              >
                <div className="px-4 py-3 border-b border-hairline-light space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="text-caption font-semibold text-ink truncate">
                        {displayName}
                      </p>
                      {user?.email && (
                        <p className="text-micro text-shade-60 truncate mt-0.5">
                          {user.email}
                        </p>
                      )}
                    </div>
                    <span className="inline-flex items-center px-2.5 py-0.5 text-[11px] font-semibold rounded-full bg-aloe-10 text-ink capitalize flex-shrink-0">
                      {roleLabel}
                    </span>
                  </div>
                  {user?.organization_name && (
                    <div className="flex items-center gap-1.5 text-micro text-shade-60">
                      <svg className="w-3.5 h-3.5 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.8} d="M19 21V5a2 2 0 00-2-2H7a2 2 0 00-2 2v16m14 0h2m-2 0h-5m-9 0H3m2 0h5M9 7h1m-1 4h1m4-4h1m-1 4h1m-5 10v-5a1 1 0 011-1h2a1 1 0 011 1v5m-4 0h4" />
                      </svg>
                      <span className="truncate font-medium text-shade-70">
                        {user.organization_name}
                      </span>
                    </div>
                  )}
                </div>

                <div className="py-1.5">
                  <Link
                    to="/settings"
                    role="menuitem"
                    onClick={() => setShowProfileMenu(false)}
                    className="flex items-center gap-2.5 px-4 py-2 text-caption text-ink hover:bg-canvas-cream transition-colors"
                  >
                    <svg className="w-4 h-4 text-shade-60" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.8} d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z" />
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.8} d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
                    </svg>
                    <span>{isAdmin ? 'Workspace Settings & Team' : 'Workspace Settings'}</span>
                  </Link>
                  <Link
                    to="/settings?tab=security"
                    role="menuitem"
                    onClick={() => setShowProfileMenu(false)}
                    className="flex items-center gap-2.5 px-4 py-2 text-caption text-ink hover:bg-canvas-cream transition-colors"
                  >
                    <svg className="w-4 h-4 text-shade-60" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.8} d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
                    </svg>
                    <span>Change Password</span>
                  </Link>
                </div>

                <div className="pt-1.5 border-t border-hairline-light">
                  <button
                    type="button"
                    role="menuitem"
                    disabled={loggingOut}
                    onClick={handleLogout}
                    className="w-full flex items-center gap-2.5 px-4 py-2 text-caption font-semibold text-red-700 hover:bg-red-50 transition-colors cursor-pointer disabled:opacity-50"
                  >
                    <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.8} d="M17 16l4-4m0 0l-4-4m4 4H7m6 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h4a3 3 0 013 3v1" />
                    </svg>
                    <span>{loggingOut ? 'Signing out...' : 'Sign Out'}</span>
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </header>
  );
};

export default Header;
