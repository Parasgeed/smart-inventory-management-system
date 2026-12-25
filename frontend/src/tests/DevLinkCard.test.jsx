// frontend/src/tests/DevLinkCard.test.jsx
import { render, screen } from '@testing-library/react';
import { describe, it, expect } from 'vitest';
import DevLinkCard from '../components/auth/DevLinkCard';

describe('DevLinkCard URL sanitization', () => {
  it.each([
    'javascript:alert(1)',
    'JAVASCRIPT:alert(1)',
    'data:text/html,<script>alert(1)</script>',
    '//evil.com/verify?token=abc',
  ])('does not render unsafe URL: %s', (unsafeUrl) => {
    const { container } = render(<DevLinkCard url={unsafeUrl} label="Verification link" />);
    expect(container.firstChild).toBeNull();
    expect(screen.queryByRole('link')).not.toBeInTheDocument();
  });

  it('renders safe relative and https URLs', () => {
    const { rerender } = render(
      <DevLinkCard url="/verify-email?token=ok123" label="Verification link" />
    );
    expect(screen.getByRole('link', { name: /open link/i })).toHaveAttribute(
      'href',
      '/verify-email?token=ok123'
    );

    rerender(
      <DevLinkCard url="https://app.example.com/verify-email?token=ok456" label="Verification link" />
    );
    expect(screen.getByRole('link', { name: /open link/i })).toHaveAttribute(
      'href',
      'https://app.example.com/verify-email?token=ok456'
    );
  });
});
