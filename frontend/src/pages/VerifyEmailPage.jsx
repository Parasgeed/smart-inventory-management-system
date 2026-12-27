// frontend/src/pages/VerifyEmailPage.jsx
import { useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import AuthShell from '../components/auth/AuthShell';
import DevLinkCard from '../components/auth/DevLinkCard';
import StatusBanner from '../components/auth/StatusBanner';
import client from '../api/client';
import { extractErrorMessage, validateEmail } from '../utils/auth';

export default function VerifyEmailPage() {
  const [searchParams] = useSearchParams();
  const token = searchParams.get('token') || '';
  const attemptedRef = useRef(false);

  const [status, setStatus] = useState(token ? 'verifying' : 'idle'); // verifying | success | error | idle
  const [message, setMessage] = useState('');

  const [email, setEmail] = useState('');
  const [emailError, setEmailError] = useState('');
  const [resendLoading, setResendLoading] = useState(false);
  const [resendMessage, setResendMessage] = useState('');
  const [resendError, setResendError] = useState('');
  const [devUrl, setDevUrl] = useState('');

  useEffect(() => {
    if (!token || attemptedRef.current) return;
    attemptedRef.current = true;

    const verify = async () => {
      try {
        const res = await client.post('/auth/verify-email', { token });
        setStatus('success');
        setMessage(res.data?.message || 'Your email address has been verified successfully.');
      } catch (err) {
        setStatus('error');
        setMessage(
          extractErrorMessage(
            err,
            'This verification link is invalid or has expired. Please request a new one below.'
          )
        );
      }
    };

    verify();
  }, [token]);

  const handleResend = async (e) => {
    e.preventDefault();
    setResendMessage('');
    setResendError('');
    setDevUrl('');

    const err = validateEmail(email);
    if (err) {
      setEmailError(err);
      return;
    }

    setEmailError('');
    setResendLoading(true);
    try {
      const res = await client.post('/auth/resend-verification', { email: email.trim() });
      setResendMessage(res.data?.message || 'Verification email sent. Please check your inbox and spam folder.');
      setDevUrl(res.data?.dev_verification_url || '');
    } catch (apiErr) {
      setResendError(extractErrorMessage(apiErr, 'Could not resend verification email.'));
    } finally {
      setResendLoading(false);
    }
  };

  return (
    <AuthShell
      title={
        status === 'success'
          ? 'Email verified'
          : status === 'verifying'
          ? 'Verifying your email'
          : 'Verify your email'
      }
      subtitle={
        status === 'success'
          ? 'Your account is active and ready to use.'
          : status === 'verifying'
          ? 'Please wait a moment while we confirm your link.'
          : 'Request a fresh verification link for your workspace account.'
      }
      footer={
        <p className="text-caption text-shade-60">
          <Link to="/login" className="font-semibold text-ink underline underline-offset-4 hover:text-shade-70">
            ← Back to Sign In
          </Link>
        </p>
      }
    >
      <div className="space-y-5">
        {status === 'verifying' && (
          <div className="flex flex-col items-center justify-center py-8 gap-3 text-shade-60" role="status">
            <svg className="animate-spin h-8 w-8 text-ink" fill="none" viewBox="0 0 24 24" aria-hidden="true">
              <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
              <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
            </svg>
            <p className="text-caption">Confirming verification token...</p>
          </div>
        )}

        {status === 'success' && (
          <div className="space-y-5">
            <StatusBanner variant="success">{message}</StatusBanner>
            <Link
              to="/login?verified=true"
              className="w-full min-h-[46px] flex items-center justify-center px-xl py-3 text-body-md font-semibold text-on-primary bg-primary rounded-full hover:bg-shade-70 transition-colors"
            >
              Sign in to workspace
            </Link>
          </div>
        )}

        {(status === 'error' || status === 'idle') && (
          <div className="space-y-5">
            {status === 'error' && <StatusBanner variant="error">{message}</StatusBanner>}
            {resendMessage && <StatusBanner variant="success">{resendMessage}</StatusBanner>}
            {resendError && <StatusBanner variant="error">{resendError}</StatusBanner>}
            {devUrl && <DevLinkCard url={devUrl} label="Verification link" />}

            <form onSubmit={handleResend} className="space-y-4" noValidate>
              <div className="space-y-1.5">
                <label htmlFor="verify-email" className="block text-caption font-semibold text-ink">
                  Work email
                </label>
                <input
                  id="verify-email"
                  name="email"
                  type="email"
                  autoComplete="email"
                  required
                  value={email}
                  onChange={(e) => {
                    setEmail(e.target.value);
                    if (emailError) setEmailError('');
                  }}
                  aria-invalid={Boolean(emailError)}
                  aria-describedby={emailError ? 'verify-email-error' : undefined}
                  placeholder="name@company.com"
                  className={`block w-full min-h-[44px] px-3.5 py-2.5 bg-canvas-light border rounded-md text-body-md text-ink placeholder-shade-50 focus:outline-none focus:ring-2 transition-colors ${
                    emailError
                      ? 'border-red-500 focus:ring-red-500'
                      : 'border-hairline-light hover:border-shade-30 focus:ring-ink'
                  }`}
                />
                {emailError && (
                  <p id="verify-email-error" role="alert" className="text-micro text-red-700 font-medium">
                    {emailError}
                  </p>
                )}
              </div>

              <button
                type="submit"
                disabled={resendLoading}
                className="w-full min-h-[46px] flex items-center justify-center px-xl py-3 text-body-md font-semibold text-on-primary bg-primary rounded-full hover:bg-shade-70 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-ink transition-colors disabled:opacity-50 cursor-pointer"
              >
                {resendLoading ? 'Sending link...' : 'Resend verification email'}
              </button>
            </form>
          </div>
        )}
      </div>
    </AuthShell>
  );
}
