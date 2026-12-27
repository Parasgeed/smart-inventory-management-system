// frontend/src/tests/DemoBanner.test.jsx
import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import DemoBanner from '../components/layout/DemoBanner';

const mockNavigate = vi.fn();
vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual('react-router-dom');
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  };
});

const mockExitDemo = vi.fn();
let mockIsDemo = true;

vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({
    isDemo: mockIsDemo,
    exitDemo: mockExitDemo,
  }),
}));

function renderBanner() {
  return render(
    <MemoryRouter>
      <DemoBanner />
    </MemoryRouter>
  );
}

describe('DemoBanner Component', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockIsDemo = true;
  });

  it('renders banner text and action buttons when isDemo is true', () => {
    renderBanner();

    expect(screen.getByRole('region', { name: /demo workspace notice/i })).toBeInTheDocument();
    expect(
      screen.getByText(/demo workspace — you're exploring sample data in read-only mode\./i)
    ).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /create your workspace/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /exit demo/i })).toBeInTheDocument();
  });

  it('calls exitDemo and navigates to /signup when clicking Create Your Workspace', () => {
    renderBanner();

    fireEvent.click(screen.getByRole('button', { name: /create your workspace/i }));

    expect(mockExitDemo).toHaveBeenCalledTimes(1);
    expect(mockNavigate).toHaveBeenCalledWith('/signup');
  });

  it('calls exitDemo and navigates to /login when clicking Exit Demo', () => {
    renderBanner();

    fireEvent.click(screen.getByRole('button', { name: /exit demo/i }));

    expect(mockExitDemo).toHaveBeenCalledTimes(1);
    expect(mockNavigate).toHaveBeenCalledWith('/login');
  });

  it('renders nothing when isDemo is false', () => {
    mockIsDemo = false;
    const { container } = renderBanner();

    expect(container.firstChild).toBeNull();
    expect(screen.queryByRole('region', { name: /demo workspace notice/i })).not.toBeInTheDocument();
  });
});
