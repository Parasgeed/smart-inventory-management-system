// frontend/src/tests/LoginPage.test.jsx
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import LoginPage from '../pages/LoginPage';
import { AuthProvider } from '../context/AuthContext';
import client from '../api/client';

vi.mock('../api/client', () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
  },
  performTokenRefresh: vi.fn(),
}));

const mockNavigate = vi.fn();
vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual('react-router-dom');
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  };
});

function renderLogin(initialEntries = ['/login']) {
  return render(
    <MemoryRouter initialEntries={initialEntries}>
      <AuthProvider>
        <LoginPage />
      </AuthProvider>
    </MemoryRouter>
  );
}

describe('LoginPage Component', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
  });

  it('renders Sign In only with forgot password and workspace signup link', () => {
    renderLogin();

    expect(screen.getByRole('heading', { name: /sign in to your workspace/i })).toBeInTheDocument();
    expect(screen.getByLabelText(/work email/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/^password/i)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /create account/i })).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/username/i)).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: /forgot password/i })).toHaveAttribute('href', '/forgot-password');
    expect(screen.getByRole('link', { name: /create a workspace/i })).toHaveAttribute('href', '/signup');
  });

  it('shows inline validation errors with WCAG attributes when submitted empty', async () => {
    renderLogin();

    fireEvent.click(screen.getByRole('button', { name: /^sign in$/i }));

    const emailErr = await screen.findByText(/email address is required/i);
    const pwdErr = screen.getByText(/password is required/i);

    expect(emailErr).toHaveAttribute('role', 'alert');
    expect(pwdErr).toHaveAttribute('role', 'alert');

    const emailInput = screen.getByLabelText(/work email/i);
    const pwdInput = screen.getByLabelText(/^password/i);

    expect(emailInput).toHaveAttribute('aria-invalid', 'true');
    expect(emailInput).toHaveAttribute('aria-describedby', emailErr.id);
    expect(pwdInput).toHaveAttribute('aria-invalid', 'true');
    expect(pwdInput).toHaveAttribute('aria-describedby', pwdErr.id);
    expect(client.post).not.toHaveBeenCalled();
  });

  it('toggles password visibility and updates aria-pressed', () => {
    renderLogin();

    const pwdInput = screen.getByLabelText(/^password/i);
    const toggleBtn = screen.getByRole('button', { name: /show password/i });

    expect(pwdInput).toHaveAttribute('type', 'password');
    expect(toggleBtn).toHaveAttribute('aria-pressed', 'false');

    fireEvent.click(toggleBtn);
    expect(pwdInput).toHaveAttribute('type', 'text');
    expect(screen.getByRole('button', { name: /hide password/i })).toHaveAttribute('aria-pressed', 'true');

    fireEvent.click(screen.getByRole('button', { name: /hide password/i }));
    expect(pwdInput).toHaveAttribute('type', 'password');
    expect(screen.getByRole('button', { name: /show password/i })).toHaveAttribute('aria-pressed', 'false');
  });

  it('shows contextual banner when redirected due to expired session', () => {
    renderLogin(['/login?reason=expired']);

    expect(screen.getByRole('alert')).toHaveTextContent(/your session has expired/i);
  });

  it('signs in via /auth/login/json and navigates to ?next= destination', async () => {
    const futureExp = Math.floor(Date.now() / 1000) + 3600;
    const payload = btoa(JSON.stringify({ exp: futureExp, sub: '1' }));
    const fakeToken = `header.${payload}.sig`;

    client.post.mockResolvedValueOnce({
      data: {
        access_token: fakeToken,
        refresh_token: 'fake-refresh-token',
        user: {
          id: 1,
          username: 'alex',
          full_name: 'Alex Rivera',
          email: 'alex@company.com',
          role_name: 'owner',
          organization_name: 'Acme',
        },
      },
    });

    renderLogin(['/login?next=%2Fproducts']);

    fireEvent.change(screen.getByLabelText(/work email/i), { target: { value: 'alex@company.com' } });
    fireEvent.change(screen.getByLabelText(/^password/i), { target: { value: 'StrongPass123' } });
    fireEvent.click(screen.getByRole('button', { name: /^sign in$/i }));

    await waitFor(() => {
      expect(client.post).toHaveBeenCalledWith('/auth/login/json', {
        email: 'alex@company.com',
        password: 'StrongPass123',
      });
      expect(localStorage.getItem('token')).toBe(fakeToken);
      expect(mockNavigate).toHaveBeenCalledWith('/products', { replace: true });
    });
  });

  it('displays safe error message on 401 invalid credentials', async () => {
    client.post.mockRejectedValueOnce({
      response: { status: 401, data: { detail: 'Invalid credentials' } },
    });

    renderLogin();

    fireEvent.change(screen.getByLabelText(/work email/i), { target: { value: 'bad@company.com' } });
    fireEvent.change(screen.getByLabelText(/^password/i), { target: { value: 'WrongPass123' } });
    fireEvent.click(screen.getByRole('button', { name: /^sign in$/i }));

    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent(/invalid email or password/i);
  });

  it('parses 422 validation error arrays into readable alert text', async () => {
    client.post.mockRejectedValueOnce({
      response: {
        status: 422,
        data: {
          detail: [
            { loc: ['body', 'email'], msg: 'value is not a valid email address' },
            { loc: ['body', 'password'], msg: 'field required' },
          ],
        },
      },
    });

    renderLogin();

    fireEvent.change(screen.getByLabelText(/work email/i), { target: { value: 'user@company.com' } });
    fireEvent.change(screen.getByLabelText(/^password/i), { target: { value: 'SomePass123' } });
    fireEvent.click(screen.getByRole('button', { name: /^sign in$/i }));

    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('value is not a valid email address field required');
    expect(alert.textContent).not.toContain('{');
  });

  it('shows safe fallback on timeout and 500 errors without JSON.stringify output', async () => {
    client.post.mockRejectedValueOnce({ code: 'ECONNABORTED' });

    renderLogin();

    fireEvent.change(screen.getByLabelText(/work email/i), { target: { value: 'user@company.com' } });
    fireEvent.change(screen.getByLabelText(/^password/i), { target: { value: 'SomePass123' } });
    fireEvent.click(screen.getByRole('button', { name: /^sign in$/i }));

    expect(await screen.findByRole('alert')).toHaveTextContent(/timed out/i);

    client.post.mockRejectedValueOnce({
      response: { status: 500, data: { unexpected: { nested: 'boom' } } },
    });

    fireEvent.click(screen.getByRole('button', { name: /^sign in$/i }));
    const serverAlert = await screen.findByText(/server error occurred/i);
    expect(serverAlert).toBeInTheDocument();
    expect(serverAlert.textContent).not.toContain('nested');
    expect(serverAlert.textContent).not.toContain('{');
  });

  it('renders resend verification CTA on 403 unverified response and posts to resend endpoint', async () => {
    client.post.mockRejectedValueOnce({
      response: { status: 403, data: { detail: 'Please verify your email address before signing in.' } },
    });

    renderLogin();

    fireEvent.change(screen.getByLabelText(/work email/i), { target: { value: 'unverified@company.com' } });
    fireEvent.change(screen.getByLabelText(/^password/i), { target: { value: 'StrongPass123' } });
    fireEvent.click(screen.getByRole('button', { name: /^sign in$/i }));

    const resendBtn = await screen.findByRole('button', { name: /resend verification email/i });
    expect(resendBtn).toBeInTheDocument();

    client.post.mockResolvedValueOnce({
      data: {
        message: 'Verification email sent.',
        dev_verification_url: 'http://localhost:5173/verify-email?token=devtok123',
      },
    });

    fireEvent.click(resendBtn);

    await waitFor(() => {
      expect(client.post).toHaveBeenCalledWith('/auth/resend-verification', {
        email: 'unverified@company.com',
      });
    });
    expect(await screen.findByText(/verification email sent/i)).toBeInTheDocument();
    expect(screen.getByText(/devtok123/)).toBeInTheDocument();
  });
});
