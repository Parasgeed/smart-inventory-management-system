// frontend/src/components/layout/DemoBanner.jsx
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';

export default function DemoBanner() {
  const { isDemo, exitDemo } = useAuth();
  const navigate = useNavigate();

  if (!isDemo) return null;

  const handleCreateWorkspace = () => {
    exitDemo();
    navigate('/signup');
  };

  const handleExitDemo = () => {
    exitDemo();
    navigate('/login');
  };

  return (
    <div
      id="demo-workspace-banner"
      role="region"
      aria-label="Demo workspace notice"
      className="bg-canvas-night text-on-dark border-b border-hairline-dark px-4 sm:px-6 lg:px-xl py-2.5 flex-shrink-0 z-20"
    >
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2.5">
        <div className="flex items-center gap-2.5 min-w-0">
          <span
            className="w-2 h-2 rounded-full bg-aloe-10 flex-shrink-0"
            aria-hidden="true"
          />
          <p className="text-micro sm:text-caption font-medium text-on-dark leading-snug">
            Demo Workspace — You&apos;re exploring sample data in read-only mode.
          </p>
        </div>

        <div className="flex items-center gap-2 flex-shrink-0">
          <button
            type="button"
            id="demo-banner-signup-btn"
            onClick={handleCreateWorkspace}
            className="min-h-[34px] px-3.5 py-1 text-micro font-semibold text-ink bg-canvas-cream rounded-full hover:bg-aloe-10 focus:outline-none focus:ring-2 focus:ring-aloe-10 focus:ring-offset-2 focus:ring-offset-canvas-night transition-colors cursor-pointer whitespace-nowrap"
          >
            Create Your Workspace
          </button>
          <button
            type="button"
            id="demo-banner-exit-btn"
            onClick={handleExitDemo}
            className="min-h-[34px] px-3.5 py-1 text-micro font-semibold text-on-dark border border-shade-60 rounded-full hover:border-on-dark hover:bg-surface-elevated-dark focus:outline-none focus:ring-2 focus:ring-on-dark focus:ring-offset-2 focus:ring-offset-canvas-night transition-colors cursor-pointer whitespace-nowrap"
          >
            Exit Demo
          </button>
        </div>
      </div>
    </div>
  );
}
