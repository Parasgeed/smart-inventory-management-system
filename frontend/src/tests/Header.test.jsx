// frontend/src/tests/Header.test.jsx
import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import Header from '../components/layout/Header';
import { AuthProvider } from '../context/AuthContext';

vi.mock('../api/client', () => ({
  default: {
    get: vi.fn().mockResolvedValue({ data: { results: [] } }),
    post: vi.fn().mockResolvedValue({ data: {} }),
  },
  performTokenRefresh: vi.fn().mockResolvedValue(null),
}));

vi.mock('../components/notifications/NotificationBell', () => ({
  default: () => <div data-testid="notification-bell" />,
}));

function makeValidToken() {
  const futureExp = Math.floor(Date.now() / 1000) + 3600;
  const payload = btoa(JSON.stringify({ exp: futureExp, sub: '1' }));
  return `header.${payload}.sig`;
}

describe('Header Component', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
  });

  it('does not crash when localStorage contains corrupted user JSON', () => {
    localStorage.setItem('token', makeValidToken());
    localStorage.setItem('user', '{corrupted-json');

    render(
      <MemoryRouter initialEntries={['/products']}>
        <AuthProvider>
          <Header />
        </AuthProvider>
      </MemoryRouter>
    );

    expect(screen.getByRole('heading', { name: /products/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /open account menu/i })).toHaveTextContent(/account/i);
  });

  it('opens and closes accessible profile dropdown with user details and workspace name', () => {
    localStorage.setItem('token', makeValidToken());
    localStorage.setItem(
      'user',
      JSON.stringify({
        id: 1,
        username: 'alex',
        full_name: 'Alex Rivera',
        email: 'alex@acme.com',
        role_name: 'owner',
        organization_name: 'Acme Logistics',
      })
    );

    render(
      <MemoryRouter initialEntries={['/']}>
        <AuthProvider>
          <Header />
        </AuthProvider>
      </MemoryRouter>
    );

    const menuBtn = screen.getByRole('button', { name: /open account menu/i });
    expect(menuBtn).toHaveAttribute('aria-expanded', 'false');

    fireEvent.click(menuBtn);
    expect(menuBtn).toHaveAttribute('aria-expanded', 'true');

    const menu = screen.getByRole('menu');
    expect(menu).toHaveTextContent('Alex Rivera');
    expect(menu).toHaveTextContent('alex@acme.com');
    expect(menu).toHaveTextContent('Acme Logistics');
    expect(screen.getByRole('menuitem', { name: /workspace settings & team/i })).toBeInTheDocument();
    expect(screen.getByRole('menuitem', { name: /sign out/i })).toBeInTheDocument();

    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('menu')).not.toBeInTheDocument();
  });
});
