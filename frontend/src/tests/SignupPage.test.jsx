// frontend/src/tests/SignupPage.test.jsx
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import SignupPage from '../pages/SignupPage';
import client from '../api/client';

vi.mock('../api/client', () => ({
  default: {
    post: vi.fn(),
  },
}));

function renderSignup() {
  return render(
    <MemoryRouter initialEntries={['/signup']}>
      <SignupPage />
    </MemoryRouter>
  );
}

describe('SignupPage Component', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('validates required fields, password match, and terms checkbox before submit', async () => {
    renderSignup();

    fireEvent.click(screen.getByRole('button', { name: /create workspace/i }));

    expect(await screen.findByText(/workspace name must be at least 2 characters/i)).toHaveAttribute('role', 'alert');
    expect(screen.getByText(/full name is required/i)).toHaveAttribute('role', 'alert');
    expect(screen.getByText(/username is required/i)).toHaveAttribute('role', 'alert');
    expect(screen.getByText(/email address is required/i)).toHaveAttribute('role', 'alert');
    expect(screen.getByText(/please agree to the terms/i)).toHaveAttribute('role', 'alert');
    expect(client.post).not.toHaveBeenCalled();

    // Password mismatch check
    fireEvent.change(screen.getByLabelText(/company \/ workspace name/i), { target: { value: 'Acme Co' } });
    fireEvent.change(screen.getByLabelText(/full name/i), { target: { value: 'Alex Rivera' } });
    fireEvent.change(screen.getByLabelText(/username/i), { target: { value: 'alex_rivera' } });
    fireEvent.change(screen.getByLabelText(/work email/i), { target: { value: 'alex@acme.com' } });
    fireEvent.change(screen.getByLabelText(/^password/i), { target: { value: 'StrongPass123' } });
    fireEvent.change(screen.getByLabelText(/confirm password/i), { target: { value: 'DifferentPass123' } });
    fireEvent.click(screen.getByRole('checkbox'));
    fireEvent.click(screen.getByRole('button', { name: /create workspace/i }));

    expect(await screen.findByText(/passwords do not match/i)).toHaveAttribute('role', 'alert');
    expect(client.post).not.toHaveBeenCalled();
  });

  it('submits signup and displays DevLinkCard with resend capability', async () => {
    client.post.mockResolvedValueOnce({
      data: {
        message: 'Workspace created successfully. Please verify your email address.',
        email: 'alex@acme.com',
        organization_slug: 'acme-co',
        organization_name: 'Acme Co',
        verification_sent: true,
        dev_verification_url: 'http://localhost:5173/verify-email?token=verify123',
      },
    });

    renderSignup();

    fireEvent.change(screen.getByLabelText(/company \/ workspace name/i), { target: { value: 'Acme Co' } });
    fireEvent.change(screen.getByLabelText(/full name/i), { target: { value: 'Alex Rivera' } });
    fireEvent.change(screen.getByLabelText(/username/i), { target: { value: 'alex_rivera' } });
    fireEvent.change(screen.getByLabelText(/work email/i), { target: { value: 'alex@acme.com' } });
    fireEvent.change(screen.getByLabelText(/^password/i), { target: { value: 'StrongPass123' } });
    fireEvent.change(screen.getByLabelText(/confirm password/i), { target: { value: 'StrongPass123' } });
    fireEvent.click(screen.getByRole('checkbox'));
    fireEvent.click(screen.getByRole('button', { name: /create workspace/i }));

    await waitFor(() => {
      expect(client.post).toHaveBeenCalledWith('/auth/signup', {
        organization_name: 'Acme Co',
        full_name: 'Alex Rivera',
        username: 'alex_rivera',
        email: 'alex@acme.com',
        password: 'StrongPass123',
      });
    });

    expect(await screen.findByRole('heading', { name: /check your email/i })).toBeInTheDocument();
    expect(screen.getByText(/verification link \(non-production\)/i)).toBeInTheDocument();
    expect(screen.getByText('http://localhost:5173/verify-email?token=verify123')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /open link/i })).toHaveAttribute(
      'href',
      'http://localhost:5173/verify-email?token=verify123'
    );

    client.post.mockResolvedValueOnce({
      data: {
        message: 'Fresh verification link sent.',
        dev_verification_url: 'http://localhost:5173/verify-email?token=verify456',
      },
    });

    fireEvent.click(screen.getByRole('button', { name: /resend verification email/i }));
    expect(await screen.findByText('http://localhost:5173/verify-email?token=verify456')).toBeInTheDocument();
  });
});
