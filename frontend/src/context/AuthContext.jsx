// frontend/src/context/AuthContext.jsx
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import client, { performTokenRefresh } from '../api/client';
import {
  clearStoredAuth,
  getStoredAuth,
  isAdminRole,
  isDemoSession,
  isTokenExpired,
  setStoredAuth,
} from '../utils/auth';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [authState, setAuthState] = useState(() => {
    const stored = getStoredAuth();
    return {
      user: stored.user,
      token: stored.token,
      refreshToken: stored.refreshToken,
    };
  });
  const [isLoading, setIsLoading] = useState(true);

  const clearAuth = useCallback(() => {
    clearStoredAuth();
    setAuthState({ user: null, token: null, refreshToken: null });
  }, []);

  const updateTokens = useCallback(({ access_token, refresh_token, user }) => {
    setAuthState((prev) => {
      const nextToken = access_token !== undefined ? access_token : prev.token;
      const nextRefresh = refresh_token !== undefined ? refresh_token : prev.refreshToken;
      const nextUser = user !== undefined ? user : prev.user;
      setStoredAuth({
        token: nextToken,
        refreshToken: nextRefresh,
        user: nextUser,
      });
      return {
        token: nextToken,
        refreshToken: nextRefresh,
        user: nextUser,
      };
    });
  }, []);

  const refreshProfile = useCallback(async () => {
    const response = await client.get('/auth/me');
    const profile = response.data;
    setStoredAuth({ user: profile });
    setAuthState((prev) => ({ ...prev, user: profile }));
    return profile;
  }, []);

  // Bootstrap session safely on mount
  useEffect(() => {
    let active = true;

    const bootstrap = async () => {
      const stored = getStoredAuth();

      if (!stored.token && !stored.refreshToken) {
        if (active) setIsLoading(false);
        return;
      }

      if (stored.token && !isTokenExpired(stored.token)) {
        if (active) {
          setAuthState({
            token: stored.token,
            refreshToken: stored.refreshToken,
            user: stored.user,
          });
        }
        // If user profile wasn't cached safely, hydrate it
        if (!stored.user) {
          try {
            const res = await client.get('/auth/me');
            if (active && res.data) {
              setStoredAuth({ user: res.data });
              setAuthState((prev) => ({ ...prev, user: res.data }));
            }
          } catch {
            // Interceptor handles 401; ignore transient profile error here
          }
        }
        if (active) setIsLoading(false);
        return;
      }

      // Access token expired/missing but refresh token exists -> attempt silent refresh
      if (stored.refreshToken && !isDemoSession(stored.user, stored.token)) {
        try {
          await performTokenRefresh();
          const refreshed = getStoredAuth();
          if (active) {
            setAuthState({
              token: refreshed.token,
              refreshToken: refreshed.refreshToken,
              user: refreshed.user,
            });
          }
        } catch {
          if (active) clearAuth();
        }
      } else {
        if (active) clearAuth();
      }

      if (active) setIsLoading(false);
    };

    bootstrap();
    return () => {
      active = false;
    };
  }, [clearAuth]);

  // Sync auth updates emitted by axios interceptor and other browser tabs
  useEffect(() => {
    const handleTokensUpdated = (event) => {
      const detail = event.detail || {};
      setAuthState((prev) => ({
        token: detail.access_token || prev.token,
        refreshToken: detail.refresh_token || prev.refreshToken,
        user: detail.user || prev.user,
      }));
    };

    const handleAuthCleared = () => {
      setAuthState({ user: null, token: null, refreshToken: null });
    };

    const handleStorage = (event) => {
      if (event.key === 'token' || event.key === 'refresh_token' || event.key === 'user' || event.key === null) {
        const stored = getStoredAuth();
        setAuthState({
          token: stored.token,
          refreshToken: stored.refreshToken,
          user: stored.user,
        });
      }
    };

    window.addEventListener('auth:tokens-updated', handleTokensUpdated);
    window.addEventListener('auth:cleared', handleAuthCleared);
    window.addEventListener('storage', handleStorage);

    return () => {
      window.removeEventListener('auth:tokens-updated', handleTokensUpdated);
      window.removeEventListener('auth:cleared', handleAuthCleared);
      window.removeEventListener('storage', handleStorage);
    };
  }, []);

  const login = useCallback(async (email, password) => {
    clearStoredAuth();
    const response = await client.post('/auth/login/json', {
      email: email.trim(),
      password,
    });
    const data = response.data || {};
    const { access_token, refresh_token, user } = data;

    setStoredAuth({
      token: access_token,
      refreshToken: refresh_token || null,
      user: user || null,
    });
    setAuthState({
      token: access_token,
      refreshToken: refresh_token || null,
      user: user || null,
    });

    if (!user && access_token) {
      const meResponse = await client.get('/auth/me');
      setStoredAuth({ user: meResponse.data });
      setAuthState((prev) => ({ ...prev, user: meResponse.data }));
      return meResponse.data;
    }

    return user;
  }, []);

  const startDemo = useCallback(async () => {
    clearStoredAuth();
    setAuthState({ user: null, token: null, refreshToken: null });

    const response = await client.post('/auth/demo');
    const data = response.data || {};
    const { access_token, user } = data;
    const demoUser = user ? { ...user, is_demo: true } : { is_demo: true };

    setStoredAuth({
      token: access_token,
      refreshToken: null,
      user: demoUser,
    });
    setAuthState({
      token: access_token,
      refreshToken: null,
      user: demoUser,
    });

    return demoUser;
  }, []);

  const exitDemo = useCallback(() => {
    clearAuth();
  }, [clearAuth]);

  const logout = useCallback(async () => {
    const { refreshToken, user, token } = getStoredAuth();
    if (isDemoSession(user, token)) {
      clearAuth();
      return;
    }
    try {
      await client.post('/auth/logout', refreshToken ? { refresh_token: refreshToken } : {});
    } catch {
      // Always clear local session even if server call fails
    } finally {
      clearAuth();
    }
  }, [clearAuth]);

  const logoutAll = useCallback(async () => {
    try {
      await client.post('/auth/logout-all');
    } finally {
      clearAuth();
    }
  }, [clearAuth]);

  const isAuthenticated = Boolean(authState.token && !isTokenExpired(authState.token));
  const isAdmin = isAdminRole(authState.user?.role_name);
  const isOwner = authState.user?.role_name?.trim().toLowerCase() === 'owner';
  const isDemo = isDemoSession(authState.user, authState.token);

  const value = useMemo(
    () => ({
      user: authState.user,
      token: authState.token,
      refreshToken: authState.refreshToken,
      isAuthenticated,
      isAdmin,
      isOwner,
      isDemo,
      isLoading,
      login,
      startDemo,
      exitDemo,
      logout,
      logoutAll,
      updateTokens,
      refreshProfile,
      clearAuth,
    }),
    [
      authState,
      isAuthenticated,
      isAdmin,
      isOwner,
      isDemo,
      isLoading,
      login,
      startDemo,
      exitDemo,
      logout,
      logoutAll,
      updateTokens,
      refreshProfile,
      clearAuth,
    ]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return ctx;
}

export default AuthContext;
