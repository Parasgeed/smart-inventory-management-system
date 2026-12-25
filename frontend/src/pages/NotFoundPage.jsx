// frontend/src/pages/NotFoundPage.jsx
import { Link } from 'react-router-dom';
import LogoMark from '../components/auth/LogoMark';
import { useAuth } from '../context/AuthContext';

export default function NotFoundPage() {
  const { isAuthenticated } = useAuth();

  return (
    <div className="min-h-screen bg-canvas-cream flex flex-col items-center justify-center px-6 py-12 text-center font-sans">
      <div className="max-w-md space-y-6">
        <div className="flex justify-center">
          <LogoMark variant="light" size="lg" />
        </div>
        <div className="space-y-2">
          <p className="text-eyebrow-cap uppercase tracking-[0.14em] text-shade-60 font-semibold">
            Error 404
          </p>
          <h1 className="font-display text-display-md font-light text-ink tracking-tight">
            Page not found
          </h1>
          <p className="text-body-md text-shade-60 leading-relaxed">
            The page you are looking for doesn’t exist or may have been moved.
          </p>
        </div>
        <div className="flex flex-col sm:flex-row items-center justify-center gap-3 pt-2">
          <Link
            to={isAuthenticated ? '/' : '/login'}
            className="min-h-[44px] inline-flex items-center justify-center px-xl py-2.5 text-body-md font-semibold text-on-primary bg-primary rounded-full hover:bg-shade-70 transition-colors"
          >
            {isAuthenticated ? 'Back to Dashboard' : 'Go to Sign In'}
          </Link>
        </div>
      </div>
    </div>
  );
}
