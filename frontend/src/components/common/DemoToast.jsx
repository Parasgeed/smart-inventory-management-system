// frontend/src/components/common/DemoToast.jsx
import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { DEMO_RESTRICTED_MESSAGE } from '../../utils/auth';

const AUTO_DISMISS_MS = 5000;

export default function DemoToast() {
  const { exitDemo } = useAuth();
  const navigate = useNavigate();
  const [message, setMessage] = useState(null);
  const timerRef = useRef(null);

  const dismiss = useCallback(() => {
    if (timerRef.current) {
      clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    setMessage(null);
  }, []);

  useEffect(() => {
    const handleRestricted = (event) => {
      const nextMessage =
        typeof event?.detail === 'string' && event.detail.trim()
          ? event.detail.trim()
          : DEMO_RESTRICTED_MESSAGE;

      setMessage(nextMessage);

      if (timerRef.current) {
        clearTimeout(timerRef.current);
      }
      timerRef.current = setTimeout(() => {
        setMessage(null);
        timerRef.current = null;
      }, AUTO_DISMISS_MS);
    };

    window.addEventListener('demo:restricted', handleRestricted);
    return () => {
      window.removeEventListener('demo:restricted', handleRestricted);
      if (timerRef.current) {
        clearTimeout(timerRef.current);
      }
    };
  }, []);

  if (!message) return null;

  const handleSignup = () => {
    dismiss();
    exitDemo();
    navigate('/signup');
  };

  return (
    <div
      id="demo-restricted-toast"
      role="status"
      aria-live="polite"
      className="fixed bottom-5 right-5 z-50 max-w-sm w-[calc(100vw-2.5rem)] bg-canvas-night text-on-dark border border-hairline-dark rounded-xl shadow-[0_16px_40px_rgba(0,0,0,0.28)] p-4 animate-fadeIn"
    >
      <div className="flex items-start gap-3">
        <span
          className="w-8 h-8 rounded-full bg-surface-elevated-dark flex items-center justify-center text-aloe-10 flex-shrink-0"
          aria-hidden="true"
        >
          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={2}
              d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z"
            />
          </svg>
        </span>

        <div className="flex-1 min-w-0">
          <p className="text-caption font-semibold text-on-dark leading-snug">
            {message}
          </p>
          <div className="mt-2.5 flex items-center gap-3">
            <button
              type="button"
              onClick={handleSignup}
              className="text-micro font-semibold text-aloe-10 underline underline-offset-2 hover:text-on-dark transition-colors cursor-pointer"
            >
              Create free account →
            </button>
          </div>
        </div>

        <button
          type="button"
          onClick={dismiss}
          aria-label="Dismiss notification"
          className="text-shade-40 hover:text-on-dark p-1 rounded-md focus:outline-none focus:ring-2 focus:ring-aloe-10 transition-colors cursor-pointer flex-shrink-0"
        >
          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
      </div>
    </div>
  );
}
