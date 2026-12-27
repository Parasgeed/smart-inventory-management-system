// frontend/src/pages/LoginPage.jsx
import { useState } from 'react';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import AuthShell from '../components/auth/AuthShell';
import DevLinkCard from '../components/auth/DevLinkCard';
import PasswordField from '../components/auth/PasswordField';
import StatusBanner from '../components/auth/StatusBanner';
import { useAuth } from '../context/AuthContext';
import client from '../api/client';
import {
  extractErrorMessage,
  getSafeNextPath,
  validateEmail,
} from '../utils/auth';

function LoginPage() {
  const { login, startDemo } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [searchParams] = useSearchParams();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fieldErrors, setFieldErrors] = useState({});
  const [formError, setFormError] = useState('');
  const [needsVerification, setNeedsVerification] = useState(false);
  const [resendState, setResendState] = useState({ loading: false, message: '', devUrl: '', error: '' });
  const [loading, setLoading] = useState(false);
  const [demoLoading, setDemoLoading] = useState(false);

  const reason = searchParams.get('reason');
  const verified = searchParams.get('verified') === 'true';
  const resetDone = searchParams.get('reset') === 'true';
  const inviteAccepted = searchParams.get('invited') === 'true';

  const getContextBanner = () => {
    if (reason === 'demo_expired') {
      return {
        variant: 'warning',
        text: 'Your 30-minute demo session expired. Launch it again or create your own workspace.',
      };
    }
    if (reason === 'expired') {
      return {
        variant: 'warning',
        text: 'Your session has expired. Please sign in again to continue.',
      };
    }
    if (verified) {
      return {
        variant: 'success',
        text: 'Your email has been verified. Sign in to access your workspace.',
      };
    }
    if (resetDone) {
      return {
        variant: 'success',
        text: 'Your password has been updated. Please sign in with your new password.',
      };
    }
    if (inviteAccepted) {
      return {
        variant: 'success',
        text: 'Invitation accepted! Sign in with your account credentials to join the workspace.',
      };
    }
    return null;
  };

  const contextBanner = getContextBanner();

  const resolveDestination = () => {
    const nextParam = searchParams.get('next');
    if (nextParam) return getSafeNextPath(nextParam);
    const fromState = location.state?.from;
    if (fromState && typeof fromState.pathname === 'string') {
      return getSafeNextPath(`${fromState.pathname}${fromState.search || ''}`);
    }
    return '/';
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setFormError('');
    setNeedsVerification(false);
    setResendState({ loading: false, message: '', devUrl: '', error: '' });

    const errors = {};
    const emailErr = validateEmail(email);
    if (emailErr) errors.email = emailErr;
    if (!password) errors.password = 'Password is required.';

    if (Object.keys(errors).length > 0) {
      setFieldErrors(errors);
      return;
    }

    setFieldErrors({});
    setLoading(true);

    try {
      await login(email.trim(), password);
      navigate(resolveDestination(), { replace: true });
    } catch (err) {
      const status = err?.response?.status;
      const msg = extractErrorMessage(
        err,
        'Unable to sign in right now. Please try again.'
      );

      if (status === 401) {
        setFormError('Invalid email or password. Please check your credentials and try again.');
      } else if (status === 403 && /verif/i.test(msg)) {
        setFormError(msg);
        setNeedsVerification(true);
      } else {
        setFormError(msg);
      }
    } finally {
      setLoading(false);
    }
  };

  const handleResendVerification = async () => {
    const emailErr = validateEmail(email);
    if (emailErr) {
      setFieldErrors((prev) => ({ ...prev, email: emailErr }));
      return;
    }
    setResendState({ loading: true, message: '', devUrl: '', error: '' });
    try {
      const res = await client.post('/auth/resend-verification', { email: email.trim() });
      setResendState({
        loading: false,
        message: res.data?.message || 'Verification email sent. Please check your inbox and spam folder.',
        devUrl: res.data?.dev_verification_url || '',
        error: '',
      });
    } catch (err) {
      setResendState({
        loading: false,
        message: '',
        devUrl: '',
        error: extractErrorMessage(err, 'Could not resend verification email. Please try again.'),
      });
    }
  };

  const handleExploreDemo = async () => {
    setFormError('');
    setNeedsVerification(false);
    setResendState({ loading: false, message: '', devUrl: '', error: '' });
    setDemoLoading(true);

    try {
      await startDemo();
      navigate('/', { replace: true });
    } catch (err) {
      const status = err?.response?.status;
      if (status === 503) {
        setFormError('The demo workspace is currently unavailable. Please try again shortly or create a free account.');
      } else if (status === 429) {
        setFormError('Too many demo requests right now. Please wait a minute and try again.');
      } else {
        setFormError(extractErrorMessage(err, 'Unable to launch the demo workspace right now. Please try again.'));
      }
    } finally {
      setDemoLoading(false);
    }
  };

  return (
    <AuthShell
      title="Sign in to your workspace"
      subtitle="Enter your work email and password to continue."
      footer={
        <div className="space-y-2 text-caption text-shade-60">
          <p>
            New company?{' '}
            <Link
              to="/signup"
              className="font-semibold text-ink underline underline-offset-4 hover:text-shade-70 transition-colors"
            >
              Create a workspace →
            </Link>
          </p>
          <p className="text-micro text-shade-60">
            Joining a team? Ask your admin for an invite link.
          </p>
        </div>
      }
    >
      <div className="space-y-5">
        {contextBanner && !formError && (
          <StatusBanner id="auth-context-banner" variant={contextBanner.variant}>
            {contextBanner.text}
          </StatusBanner>
        )}

        {formError && (
          <StatusBanner id="auth-error-alert" variant="error">
            <p>{formError}</p>
            {needsVerification && (
              <div className="mt-2.5">
                <button
                  type="button"
                  onClick={handleResendVerification}
                  disabled={resendState.loading}
                  className="text-caption font-semibold text-red-900 underline underline-offset-2 hover:text-ink transition-colors cursor-pointer disabled:opacity-50"
                >
                  {resendState.loading ? 'Sending...' : 'Resend verification email'}
                </button>
              </div>
            )}
          </StatusBanner>
        )}

        {resendState.message && (
          <StatusBanner variant="success">
            <p>{resendState.message}</p>
          </StatusBanner>
        )}

        {resendState.devUrl && (
          <DevLinkCard url={resendState.devUrl} label="Verification link" />
        )}

        {resendState.error && (
          <StatusBanner variant="error">{resendState.error}</StatusBanner>
        )}

        <form className="space-y-5" onSubmit={handleSubmit} noValidate>
          <div className="space-y-1.5">
            <label htmlFor="email" className="block text-caption font-semibold text-ink">
              Work email
            </label>
            <input
              id="email"
              name="email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => {
                setEmail(e.target.value);
                if (fieldErrors.email) {
                  setFieldErrors((prev) => ({ ...prev, email: '' }));
                }
              }}
              aria-invalid={Boolean(fieldErrors.email)}
              aria-describedby={fieldErrors.email ? 'email-error' : undefined}
              placeholder="name@company.com"
              className={`block w-full min-h-[44px] px-3.5 py-2.5 bg-canvas-light border rounded-md text-body-md text-ink placeholder-shade-50 focus:outline-none focus:ring-2 transition-colors ${
                fieldErrors.email
                  ? 'border-red-500 focus:ring-red-500 focus:border-red-500'
                  : 'border-hairline-light hover:border-shade-30 focus:ring-ink focus:border-ink'
              }`}
            />
            {fieldErrors.email && (
              <p id="email-error" role="alert" className="text-micro text-red-700 font-medium">
                {fieldErrors.email}
              </p>
            )}
          </div>

          <PasswordField
            id="password"
            name="password"
            label="Password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => {
              setPassword(e.target.value);
              if (fieldErrors.password) {
                setFieldErrors((prev) => ({ ...prev, password: '' }));
              }
            }}
            placeholder="Enter your password"
            error={fieldErrors.password}
            labelRight={
              <Link
                to="/forgot-password"
                className="text-micro font-medium text-shade-60 hover:text-ink underline underline-offset-2 transition-colors"
              >
                Forgot password?
              </Link>
            }
          />

          <button
            id="submit-auth-btn"
            type="submit"
            disabled={loading || demoLoading}
            className="w-full min-h-[46px] flex items-center justify-center gap-2 px-xl py-3 text-body-md font-semibold text-on-primary bg-primary rounded-full hover:bg-shade-70 active:bg-shade-70 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-ink transition-colors disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
          >
            {loading ? (
              <>
                <svg className="animate-spin h-4 w-4 text-on-primary" fill="none" viewBox="0 0 24 24" aria-hidden="true">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
                </svg>
                <span>Signing in...</span>
              </>
            ) : (
              'Sign In'
            )}
          </button>
        </form>

        <div className="relative py-1">
          <div className="absolute inset-0 flex items-center" aria-hidden="true">
            <div className="w-full border-t border-hairline-light" />
          </div>
          <div className="relative flex justify-center">
            <span className="bg-canvas-light px-3 text-eyebrow-cap uppercase tracking-wider text-shade-50">
              Or
            </span>
          </div>
        </div>

        <div className="space-y-2 text-center">
          <button
            id="explore-demo-btn"
            type="button"
            onClick={handleExploreDemo}
            disabled={loading || demoLoading}
            className="w-full min-h-[46px] flex items-center justify-center gap-2 px-xl py-3 text-body-md font-semibold text-ink bg-canvas-cream border border-ink rounded-full hover:bg-aloe-10/40 active:bg-aloe-10/60 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-ink transition-colors disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
          >
            {demoLoading ? (
              <>
                <svg className="animate-spin h-4 w-4 text-ink" fill="none" viewBox="0 0 24 24" aria-hidden="true">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
                </svg>
                <span>Launching demo...</span>
              </>
            ) : (
              'Explore Demo'
            )}
          </button>
          <p className="text-micro text-shade-60">
            Explore a sample business workspace. No signup required.
          </p>
        </div>
      </div>
    </AuthShell>
  );
}

export default LoginPage;
