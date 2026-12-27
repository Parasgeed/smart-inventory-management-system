// frontend/src/utils/auth.js

export const TOKEN_KEY = 'token';
export const REFRESH_TOKEN_KEY = 'refresh_token';
export const USER_KEY = 'user';

export const DEMO_ORGANIZATION_SLUG = 'novamart-demo';
export const DEMO_RESTRICTED_MESSAGE = 'Create a free account to use this feature.';

export const PUBLIC_AUTH_ROUTES = [
  '/login',
  '/signup',
  '/verify-email',
  '/forgot-password',
  '/reset-password',
  '/accept-invite',
];

export function safeParseJSON(raw) {
  if (!raw || typeof raw !== 'string') return null;
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

export function decodeJwtPayload(token) {
  if (!token || typeof token !== 'string') return null;
  try {
    const parts = token.split('.');
    if (parts.length !== 3) return null;
    const base64 = parts[1].replace(/-/g, '+').replace(/_/g, '/');
    const padded = base64 + '='.repeat((4 - (base64.length % 4)) % 4);
    const decoded = atob(padded);
    return JSON.parse(decoded);
  } catch {
    return null;
  }
}

export function isTokenExpired(token, bufferSeconds = 15) {
  const payload = decodeJwtPayload(token);
  if (!payload || typeof payload.exp !== 'number') {
    return true;
  }
  const nowSeconds = Date.now() / 1000;
  return payload.exp <= nowSeconds + bufferSeconds;
}

export function getStoredAuth() {
  try {
    const token = localStorage.getItem(TOKEN_KEY) || null;
    const refreshToken = localStorage.getItem(REFRESH_TOKEN_KEY) || null;
    const user = safeParseJSON(localStorage.getItem(USER_KEY));
    return { token, refreshToken, user };
  } catch {
    return { token: null, refreshToken: null, user: null };
  }
}

export function setStoredAuth({ token, refreshToken, user }) {
  try {
    if (token !== undefined) {
      if (token) localStorage.setItem(TOKEN_KEY, token);
      else localStorage.removeItem(TOKEN_KEY);
    }
    if (refreshToken !== undefined) {
      if (refreshToken) localStorage.setItem(REFRESH_TOKEN_KEY, refreshToken);
      else localStorage.removeItem(REFRESH_TOKEN_KEY);
    }
    if (user !== undefined) {
      if (user) localStorage.setItem(USER_KEY, JSON.stringify(user));
      else localStorage.removeItem(USER_KEY);
    }
  } catch {
    // Ignore storage quota or restricted context errors
  }
}

export function clearStoredAuth() {
  try {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(REFRESH_TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
  } catch {
    // Ignore storage errors
  }
}

export function isAdminRole(roleName) {
  if (!roleName || typeof roleName !== 'string') return false;
  const normalized = roleName.trim().toLowerCase();
  return normalized === 'owner' || normalized === 'admin';
}

export function isDemoSession(user, token) {
  if (user?.is_demo === true) return true;
  if (user?.organization_slug === DEMO_ORGANIZATION_SLUG) return true;
  const payload = decodeJwtPayload(token);
  return payload?.is_demo === true;
}

export function dispatchDemoRestricted(message = DEMO_RESTRICTED_MESSAGE) {
  if (typeof window !== 'undefined' && typeof window.dispatchEvent === 'function') {
    window.dispatchEvent(new CustomEvent('demo:restricted', { detail: message }));
  }
}

export function getUtf8ByteLength(str) {
  if (typeof TextEncoder !== 'undefined') {
    return new TextEncoder().encode(str || '').length;
  }
  return (str || '').length;
}

export function validatePasswordRules(password = '') {
  const value = String(password);
  const byteLength = getUtf8ByteLength(value);
  const minLength = value.length >= 10;
  const maxBytes = byteLength <= 72;
  const hasUpper = /[A-Z]/.test(value);
  const hasLower = /[a-z]/.test(value);
  const hasDigit = /\d/.test(value);
  const valid = minLength && maxBytes && hasUpper && hasLower && hasDigit;

  let error = '';
  if (!minLength) error = 'Password must be at least 10 characters long.';
  else if (!maxBytes) error = 'Password must not exceed 72 UTF-8 bytes.';
  else if (!hasUpper) error = 'Password must include at least one uppercase letter.';
  else if (!hasLower) error = 'Password must include at least one lowercase letter.';
  else if (!hasDigit) error = 'Password must include at least one number.';

  return { minLength, maxBytes, hasUpper, hasLower, hasDigit, byteLength, valid, error };
}

export function validateEmail(email = '') {
  const trimmed = String(email).trim();
  if (!trimmed) return 'Email address is required.';
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmed)) {
    return 'Please enter a valid email address.';
  }
  return '';
}

export function validateUsername(username = '') {
  const trimmed = String(username).trim();
  if (!trimmed) return 'Username is required.';
  if (trimmed.length < 3 || trimmed.length > 30) {
    return 'Username must be between 3 and 30 characters.';
  }
  if (!/^[a-zA-Z0-9_]+$/.test(trimmed)) {
    return 'Username can only contain letters, numbers, and underscores.';
  }
  return '';
}

export function getSafeNextPath(raw) {
  if (!raw || typeof raw !== 'string') return '/';
  const trimmed = raw.trim();
  // Prevent open redirects (must be relative single-slash path)
  if (!trimmed.startsWith('/') || trimmed.startsWith('//') || trimmed.startsWith('/\\')) {
    return '/';
  }
  const pathOnly = trimmed.split('?')[0].split('#')[0];
  if (PUBLIC_AUTH_ROUTES.includes(pathOnly)) {
    return '/';
  }
  return trimmed;
}

export function isPublicAuthRoute(pathname) {
  return PUBLIC_AUTH_ROUTES.some((route) => pathname === route || pathname.startsWith(`${route}/`));
}

export function extractErrorMessage(err, fallback = 'Something went wrong. Please try again.') {
  if (!err) return fallback;

  if (err.code === 'ECONNABORTED') {
    return 'The request timed out. Please check your connection and try again.';
  }

  if (!err.response) {
    return 'Unable to reach the server. Please check your connection and try again.';
  }

  const { status, data } = err.response;

  if (data && typeof data.detail === 'string' && data.detail.trim()) {
    return data.detail.trim();
  }

  if (data && Array.isArray(data.detail) && data.detail.length > 0) {
    const messages = data.detail
      .map((item) => (item && typeof item.msg === 'string' ? item.msg : null))
      .filter(Boolean);
    if (messages.length > 0) {
      return messages.join(' ');
    }
  }

  if (data && typeof data.message === 'string' && data.message.trim()) {
    return data.message.trim();
  }

  if (status === 401) return 'Invalid credentials or your session has expired.';
  if (status === 403) return 'You do not have permission to perform this action.';
  if (status === 404) return 'The requested resource was not found.';
  if (status === 429) return 'Too many requests. Please wait a moment and try again.';
  if (status >= 500) return 'A server error occurred. Please try again shortly.';

  return fallback;
}
