// frontend/src/pages/ForgotPasswordPage.jsx
import { useState } from 'react';
import { Link } from 'react-router-dom';
import AuthShell from '../components/auth/AuthShell';
import DevLinkCard from '../components/auth/DevLinkCard';
import StatusBanner from '../components/auth/StatusBanner';
import client from '../api/client';
import { extractErrorMessage, validateEmail } from '../utils/auth';

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState('');
  const [emailError, setEmailError] = useState('');
  const [formError, setFormError] = useState('');
  const [loading, setLoading] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [message, setMessage] = useState('');
  const [devResetUrl, setDevResetUrl] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setFormError('');

    const err = validateEmail(email);
    if (err) {
      setEmailError(err);
      return;
    }

    setEmailError('');
    setLoading(true);
    try {
      const res = await client.post('/auth/forgot-password', { email: email.trim() });
      setSubmitted(true);
      setMessage(
        res.data?.message ||
          'If an account exists with this email, a password reset link will be sent. Please check your inbox and spam folder.'
      );
      setDevResetUrl(res.data?.dev_reset_url || '');
    } catch (apiErr) {
      setFormError(
        extractErrorMessage(apiErr, 'Unable to process your request right now. Please try again.')
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthShell
      title="Reset your password"
      subtitle="Enter your work email and we will send you a password reset link."
      footer={
        <p className="text-caption text-shade-60">
          Remembered your password?{' '}
          <Link to="/login" className="font-semibold text-ink underline underline-offset-4 hover:text-shade-70">
            Back to Sign In
          </Link>
        </p>
      }
    >
      {submitted ? (
        <div className="space-y-5">
          <StatusBanner variant="success">{message}</StatusBanner>
          <p className="text-caption text-shade-60 leading-relaxed">
            Please check your inbox and spam folder for a link to choose a new password. The link expires shortly for your security.
          </p>
          {devResetUrl && <DevLinkCard url={devResetUrl} label="Password reset link" />}
          <div className="space-y-3 pt-1">
            <Link
              to="/login"
              className="w-full min-h-[46px] flex items-center justify-center px-xl py-3 text-body-md font-semibold text-on-primary bg-primary rounded-full hover:bg-shade-70 transition-colors"
            >
              Return to Sign In
            </Link>
            <button
              type="button"
              onClick={() => {
                setSubmitted(false);
                setDevResetUrl('');
              }}
              className="w-full min-h-[44px] px-xl py-2.5 text-caption font-semibold text-ink bg-canvas-light border border-hairline-light rounded-full hover:bg-canvas-cream transition-colors cursor-pointer"
            >
              Use a different email
            </button>
          </div>
        </div>
      ) : (
        <div className="space-y-5">
          {formError && <StatusBanner variant="error">{formError}</StatusBanner>}

          <form onSubmit={handleSubmit} className="space-y-5" noValidate>
            <div className="space-y-1.5">
              <label htmlFor="forgot-email" className="block text-caption font-semibold text-ink">
                Work email
              </label>
              <input
                id="forgot-email"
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
                aria-describedby={emailError ? 'forgot-email-error' : undefined}
                placeholder="name@company.com"
                className={`block w-full min-h-[44px] px-3.5 py-2.5 bg-canvas-light border rounded-md text-body-md text-ink placeholder-shade-50 focus:outline-none focus:ring-2 transition-colors ${
                  emailError
                    ? 'border-red-500 focus:ring-red-500'
                    : 'border-hairline-light hover:border-shade-30 focus:ring-ink'
                }`}
              />
              {emailError && (
                <p id="forgot-email-error" role="alert" className="text-micro text-red-700 font-medium">
                  {emailError}
                </p>
              )}
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full min-h-[46px] flex items-center justify-center px-xl py-3 text-body-md font-semibold text-on-primary bg-primary rounded-full hover:bg-shade-70 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-ink transition-colors disabled:opacity-50 cursor-pointer"
            >
              {loading ? 'Sending reset link...' : 'Send reset link'}
            </button>
          </form>
        </div>
      )}
    </AuthShell>
  );
}
