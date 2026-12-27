// frontend/src/api/client.js
import axios from 'axios';
import {
  clearStoredAuth,
  DEMO_RESTRICTED_MESSAGE,
  dispatchDemoRestricted,
  getStoredAuth,
  isDemoSession,
  isPublicAuthRoute,
  isTokenExpired,
  setStoredAuth,
} from '../utils/auth';

const API_BASE_URL = import.meta.env.VITE_API_URL || '/api/v1';

const PUBLIC_AUTH_PATHS = new Set([
  '/auth/login',
  '/auth/login/json',
  '/auth/demo',
  '/auth/signup',
  '/auth/refresh',
  '/auth/forgot-password',
  '/auth/reset-password',
  '/auth/verify-email',
  '/auth/resend-verification',
  '/auth/invitations/accept',
]);

function getBasePathname() {
  try {
    const origin =
      typeof window !== 'undefined' ? window.location.origin : 'http://localhost';
    return new URL(API_BASE_URL, origin).pathname.replace(/\/+$/, '');
  } catch {
    return '/api/v1';
  }
}

const API_BASE_PATHNAME = getBasePathname();

function isPublicAuthRequest(url) {
  if (!url || typeof url !== 'string') return false;
  try {
    const origin =
      typeof window !== 'undefined' ? window.location.origin : 'http://localhost';
    const raw = url.trim();
    const parsed = /^https?:\/\//i.test(raw)
      ? new URL(raw)
      : raw.startsWith('/')
      ? new URL(raw, origin)
      : new URL(`${API_BASE_PATHNAME}/${raw}`, origin);

    let pathname = parsed.pathname.replace(/\/+$/, '') || '/';
    if (
      API_BASE_PATHNAME &&
      API_BASE_PATHNAME !== '/' &&
      (pathname === API_BASE_PATHNAME || pathname.startsWith(`${API_BASE_PATHNAME}/`))
    ) {
      pathname = pathname.slice(API_BASE_PATHNAME.length) || '/';
    }
    return PUBLIC_AUTH_PATHS.has(pathname);
  } catch {
    return false;
  }
}

const client = axios.create({
  baseURL: API_BASE_URL,
  timeout: 15000,
  headers: {
    'Content-Type': 'application/json',
  },
});

let refreshPromise = null;
let isRedirectingToLogin = false;

function dispatchAuthEvent(name, detail) {
  if (typeof window !== 'undefined' && typeof window.dispatchEvent === 'function') {
    window.dispatchEvent(new CustomEvent(name, { detail }));
  }
}

async function executeRefreshLocked(tokenBeforeLock) {
  // Re-read storage inside the cross-tab lock in case another tab already rotated tokens
  const latest = getStoredAuth();
  if (
    latest.token &&
    latest.token !== tokenBeforeLock &&
    !isTokenExpired(latest.token)
  ) {
    isRedirectingToLogin = false;
    dispatchAuthEvent('auth:tokens-updated', {
      access_token: latest.token,
      refresh_token: latest.refreshToken,
      user: latest.user,
    });
    return latest.token;
  }

  if (!latest.refreshToken) {
    throw new Error('No refresh token available');
  }

  const response = await axios.post(
    `${API_BASE_URL}/auth/refresh`,
    { refresh_token: latest.refreshToken },
    {
      timeout: 15000,
      headers: { 'Content-Type': 'application/json' },
    }
  );

  const data = response.data || {};
  const nextToken = data.access_token;
  const nextRefreshToken = data.refresh_token || latest.refreshToken;
  const nextUser = data.user;

  if (!nextToken) {
    throw new Error('Refresh response missing access token');
  }

  setStoredAuth({
    token: nextToken,
    refreshToken: nextRefreshToken,
    ...(nextUser ? { user: nextUser } : {}),
  });

  isRedirectingToLogin = false;
  dispatchAuthEvent('auth:tokens-updated', {
    access_token: nextToken,
    refresh_token: nextRefreshToken,
    user: nextUser,
  });

  return nextToken;
}

export async function performTokenRefresh() {
  if (refreshPromise) return refreshPromise;

  const { token: tokenBeforeLock, refreshToken } = getStoredAuth();
  if (!refreshToken) {
    return Promise.reject(new Error('No refresh token available'));
  }

  const run = () => {
    if (
      typeof navigator !== 'undefined' &&
      navigator.locks &&
      typeof navigator.locks.request === 'function'
    ) {
      return navigator.locks.request('auth-refresh', () =>
        executeRefreshLocked(tokenBeforeLock)
      );
    }
    return executeRefreshLocked(tokenBeforeLock);
  };

  refreshPromise = run().finally(() => {
    refreshPromise = null;
  });

  return refreshPromise;
}

function redirectToLoginExpired() {
  clearStoredAuth();
  dispatchAuthEvent('auth:cleared', { reason: 'expired' });

  if (typeof window === 'undefined') return;
  if (isPublicAuthRoute(window.location.pathname)) return;
  if (isRedirectingToLogin) return;

  isRedirectingToLogin = true;
  const currentPath = `${window.location.pathname}${window.location.search}`;
  const nextParam = encodeURIComponent(currentPath);
  window.location.replace(`/login?reason=expired&next=${nextParam}`);
}

function redirectToLoginDemoExpired() {
  clearStoredAuth();
  dispatchAuthEvent('auth:cleared', { reason: 'demo_expired' });

  if (typeof window === 'undefined') return;
  if (isPublicAuthRoute(window.location.pathname)) return;
  if (isRedirectingToLogin) return;

  isRedirectingToLogin = true;
  window.location.replace('/login?reason=demo_expired');
}

// Request Interceptor: Inject JWT token only on non-public requests
client.interceptors.request.use(
  (config) => {
    if (!isPublicAuthRequest(config.url)) {
      const { token } = getStoredAuth();
      if (token) {
        config.headers = config.headers || {};
        config.headers.Authorization = `Bearer ${token}`;
      }
    } else if (config.headers && 'Authorization' in config.headers) {
      delete config.headers.Authorization;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// Response Interceptor: Single-flight refresh on 401 and demo guardrails
client.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error.config;
    const status = error.response?.status;
    const detail = error.response?.data?.detail;

    if (
      status === 403 &&
      typeof detail === 'string' &&
      detail.includes('Create a free account')
    ) {
      dispatchDemoRestricted(DEMO_RESTRICTED_MESSAGE);
      return Promise.reject(error);
    }

    if (
      status !== 401 ||
      !originalRequest ||
      isPublicAuthRequest(originalRequest.url)
    ) {
      return Promise.reject(error);
    }

    const stored = getStoredAuth();
    if (isDemoSession(stored.user, stored.token)) {
      redirectToLoginDemoExpired();
      return Promise.reject(error);
    }

    if (originalRequest._retry) {
      redirectToLoginExpired();
      return Promise.reject(error);
    }

    const { refreshToken } = stored;
    if (!refreshToken) {
      redirectToLoginExpired();
      return Promise.reject(error);
    }

    originalRequest._retry = true;

    try {
      const newAccessToken = await performTokenRefresh();
      originalRequest.headers = originalRequest.headers || {};
      originalRequest.headers.Authorization = `Bearer ${newAccessToken}`;
      return client(originalRequest);
    } catch (refreshError) {
      redirectToLoginExpired();
      return Promise.reject(refreshError);
    }
  }
);

export default client;
