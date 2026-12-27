// frontend/src/pages/SignupPage.jsx
import { useState } from 'react';
import { Link } from 'react-router-dom';
import AuthShell from '../components/auth/AuthShell';
import DevLinkCard from '../components/auth/DevLinkCard';
import PasswordField from '../components/auth/PasswordField';
import PasswordStrength from '../components/auth/PasswordStrength';
import StatusBanner from '../components/auth/StatusBanner';
import client from '../api/client';
import {
  extractErrorMessage,
  validateEmail,
  validatePasswordRules,
  validateUsername,
} from '../utils/auth';

export default function SignupPage() {
  const [form, setForm] = useState({
    organization_name: '',
    full_name: '',
    username: '',
    email: '',
    password: '',
    confirmPassword: '',
    acceptedTerms: false,
  });
  const [fieldErrors, setFieldErrors] = useState({});
  const [formError, setFormError] = useState('');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [resendState, setResendState] = useState({ loading: false, message: '', error: '', devUrl: '' });

  const updateField = (name, value) => {
    setForm((prev) => ({ ...prev, [name]: value }));
    if (fieldErrors[name]) {
      setFieldErrors((prev) => ({ ...prev, [name]: '' }));
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setFormError('');

    const errors = {};
    if (!form.organization_name.trim() || form.organization_name.trim().length < 2) {
      errors.organization_name = 'Company or workspace name must be at least 2 characters.';
    }
    if (!form.full_name.trim() || form.full_name.trim().length < 2) {
      errors.full_name = 'Full name is required.';
    }
    const usernameErr = validateUsername(form.username);
    if (usernameErr) errors.username = usernameErr;

    const emailErr = validateEmail(form.email);
    if (emailErr) errors.email = emailErr;

    const passwordCheck = validatePasswordRules(form.password);
    if (!passwordCheck.valid) errors.password = passwordCheck.error;

    if (form.password !== form.confirmPassword) {
      errors.confirmPassword = 'Passwords do not match.';
    }
    if (!form.acceptedTerms) {
      errors.acceptedTerms = 'Please agree to the Terms and Privacy Policy to continue.';
    }

    if (Object.keys(errors).length > 0) {
      setFieldErrors(errors);
      return;
    }

    setFieldErrors({});
    setLoading(true);

    try {
      const response = await client.post('/auth/signup', {
        organization_name: form.organization_name.trim(),
        full_name: form.full_name.trim(),
        username: form.username.trim(),
        email: form.email.trim(),
        password: form.password,
      });
      setResult(response.data);
    } catch (err) {
      setFormError(
        extractErrorMessage(err, 'Could not create your workspace. Please try again.')
      );
    } finally {
      setLoading(false);
    }
  };

  const handleResend = async () => {
    const emailToUse = result?.email || form.email.trim();
    setResendState({ loading: true, message: '', error: '', devUrl: '' });
    try {
      const res = await client.post('/auth/resend-verification', { email: emailToUse });
      setResendState({
        loading: false,
        message: res.data?.message || 'Verification email resent.',
        error: '',
        devUrl: res.data?.dev_verification_url || '',
      });
    } catch (err) {
      setResendState({
        loading: false,
        message: '',
        error: extractErrorMessage(err, 'Could not resend verification email.'),
        devUrl: '',
      });
    }
  };

  if (result) {
    const devUrl = resendState.devUrl || result.dev_verification_url;
    return (
      <AuthShell
        title="Check your email"
        subtitle="We created your workspace and sent a verification link."
        footer={
          <p className="text-caption text-shade-60">
            Already verified?{' '}
            <Link to="/login" className="font-semibold text-ink underline underline-offset-4 hover:text-shade-70">
              Sign in →
            </Link>
          </p>
        }
      >
        <div className="space-y-5">
          <div className="w-12 h-12 rounded-full bg-aloe-10 text-ink flex items-center justify-center">
            <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.8} d="M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
            </svg>
          </div>

          <StatusBanner variant="success">
            <p className="font-semibold text-ink">
              {result.organization_name || form.organization_name}
            </p>
            <p className="mt-0.5 text-caption text-ink">
              {result.message || `We sent a verification email to ${result.email || form.email}.`}
            </p>
          </StatusBanner>

          <p className="text-caption text-shade-60 leading-relaxed">
            Please check your inbox and spam folder and click the verification link sent to{' '}
            <span className="font-semibold text-ink">{result.email || form.email}</span>{' '}
            to activate your owner account and sign in.
          </p>

          {devUrl && <DevLinkCard url={devUrl} label="Verification link" />}

          {resendState.message && (
            <StatusBanner variant="info">{resendState.message}</StatusBanner>
          )}
          {resendState.error && (
            <StatusBanner variant="error">{resendState.error}</StatusBanner>
          )}

          <div className="space-y-3 pt-2">
            <Link
              to="/login"
              className="w-full min-h-[46px] flex items-center justify-center px-xl py-3 text-body-md font-semibold text-on-primary bg-primary rounded-full hover:bg-shade-70 transition-colors"
            >
              Go to Sign In
            </Link>
            <button
              type="button"
              onClick={handleResend}
              disabled={resendState.loading}
              className="w-full min-h-[44px] px-xl py-2.5 text-caption font-semibold text-ink bg-canvas-light border border-ink rounded-full hover:bg-canvas-cream transition-colors cursor-pointer disabled:opacity-50"
            >
              {resendState.loading ? 'Resending...' : 'Resend verification email'}
            </button>
          </div>
        </div>
      </AuthShell>
    );
  }

  return (
    <AuthShell
      title="Create your workspace"
      subtitle="Set up your company account and start tracking inventory."
      footer={
        <p className="text-caption text-shade-60">
          Already have an account?{' '}
          <Link
            to="/login"
            className="font-semibold text-ink underline underline-offset-4 hover:text-shade-70 transition-colors"
          >
            Sign in
          </Link>
        </p>
      }
    >
      <div className="space-y-5">
        {formError && <StatusBanner variant="error">{formError}</StatusBanner>}

        <form className="space-y-4" onSubmit={handleSubmit} noValidate>
          <div className="space-y-1.5">
            <label htmlFor="organization_name" className="block text-caption font-semibold text-ink">
              Company / workspace name
            </label>
            <input
              id="organization_name"
              name="organization_name"
              type="text"
              autoComplete="organization"
              required
              value={form.organization_name}
              onChange={(e) => updateField('organization_name', e.target.value)}
              aria-invalid={Boolean(fieldErrors.organization_name)}
              aria-describedby={fieldErrors.organization_name ? 'org-error' : undefined}
              placeholder="Acme Distribution"
              className={`block w-full min-h-[44px] px-3.5 py-2.5 bg-canvas-light border rounded-md text-body-md text-ink placeholder-shade-50 focus:outline-none focus:ring-2 transition-colors ${
                fieldErrors.organization_name
                  ? 'border-red-500 focus:ring-red-500'
                  : 'border-hairline-light hover:border-shade-30 focus:ring-ink'
              }`}
            />
            {fieldErrors.organization_name && (
              <p id="org-error" role="alert" className="text-micro text-red-700 font-medium">
                {fieldErrors.organization_name}
              </p>
            )}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-1.5">
              <label htmlFor="full_name" className="block text-caption font-semibold text-ink">
                Full name
              </label>
              <input
                id="full_name"
                name="full_name"
                type="text"
                autoComplete="name"
                required
                value={form.full_name}
                onChange={(e) => updateField('full_name', e.target.value)}
                aria-invalid={Boolean(fieldErrors.full_name)}
                aria-describedby={fieldErrors.full_name ? 'full-name-error' : undefined}
                placeholder="Alex Rivera"
                className={`block w-full min-h-[44px] px-3.5 py-2.5 bg-canvas-light border rounded-md text-body-md text-ink placeholder-shade-50 focus:outline-none focus:ring-2 transition-colors ${
                  fieldErrors.full_name
                    ? 'border-red-500 focus:ring-red-500'
                    : 'border-hairline-light hover:border-shade-30 focus:ring-ink'
                }`}
              />
              {fieldErrors.full_name && (
                <p id="full-name-error" role="alert" className="text-micro text-red-700 font-medium">
                  {fieldErrors.full_name}
                </p>
              )}
            </div>

            <div className="space-y-1.5">
              <label htmlFor="username" className="block text-caption font-semibold text-ink">
                Username
              </label>
              <input
                id="username"
                name="username"
                type="text"
                autoComplete="username"
                required
                value={form.username}
                onChange={(e) => updateField('username', e.target.value)}
                aria-invalid={Boolean(fieldErrors.username)}
                aria-describedby={fieldErrors.username ? 'username-error' : 'username-helper'}
                placeholder="alex_rivera"
                className={`block w-full min-h-[44px] px-3.5 py-2.5 bg-canvas-light border rounded-md text-body-md text-ink placeholder-shade-50 focus:outline-none focus:ring-2 transition-colors ${
                  fieldErrors.username
                    ? 'border-red-500 focus:ring-red-500'
                    : 'border-hairline-light hover:border-shade-30 focus:ring-ink'
                }`}
              />
              {fieldErrors.username ? (
                <p id="username-error" role="alert" className="text-micro text-red-700 font-medium">
                  {fieldErrors.username}
                </p>
              ) : (
                <p id="username-helper" className="text-micro text-shade-60">
                  3–30 letters, numbers, or _
                </p>
              )}
            </div>
          </div>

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
              value={form.email}
              onChange={(e) => updateField('email', e.target.value)}
              aria-invalid={Boolean(fieldErrors.email)}
              aria-describedby={fieldErrors.email ? 'email-error' : undefined}
              placeholder="name@company.com"
              className={`block w-full min-h-[44px] px-3.5 py-2.5 bg-canvas-light border rounded-md text-body-md text-ink placeholder-shade-50 focus:outline-none focus:ring-2 transition-colors ${
                fieldErrors.email
                  ? 'border-red-500 focus:ring-red-500'
                  : 'border-hairline-light hover:border-shade-30 focus:ring-ink'
              }`}
            />
            {fieldErrors.email && (
              <p id="email-error" role="alert" className="text-micro text-red-700 font-medium">
                {fieldErrors.email}
              </p>
            )}
          </div>

          <div>
            <PasswordField
              id="password"
              name="password"
              label="Password"
              autoComplete="new-password"
              required
              value={form.password}
              onChange={(e) => updateField('password', e.target.value)}
              placeholder="Create a strong password"
              error={fieldErrors.password}
              describedByIds={['signup-password-rules']}
            />
            <PasswordStrength id="signup-password-rules" password={form.password} />
          </div>

          <PasswordField
            id="confirmPassword"
            name="confirmPassword"
            label="Confirm password"
            autoComplete="new-password"
            required
            value={form.confirmPassword}
            onChange={(e) => updateField('confirmPassword', e.target.value)}
            placeholder="Re-enter your password"
            error={fieldErrors.confirmPassword}
          />

          <div className="space-y-1 pt-1">
            <label className="flex items-start gap-2.5 cursor-pointer select-none">
              <input
                type="checkbox"
                name="acceptedTerms"
                checked={form.acceptedTerms}
                onChange={(e) => updateField('acceptedTerms', e.target.checked)}
                aria-invalid={Boolean(fieldErrors.acceptedTerms)}
                aria-describedby={fieldErrors.acceptedTerms ? 'terms-error' : undefined}
                className="mt-1 h-4 w-4 rounded border-shade-40 text-ink focus:ring-ink cursor-pointer"
              />
              <span className="text-micro text-shade-60 leading-relaxed">
                I agree to the{' '}
                <a href="#terms" onClick={(e) => e.preventDefault()} className="text-ink font-medium underline underline-offset-2">
                  Terms of Service
                </a>{' '}
                and{' '}
                <a href="#privacy" onClick={(e) => e.preventDefault()} className="text-ink font-medium underline underline-offset-2">
                  Privacy Policy
                </a>
                .
              </span>
            </label>
            {fieldErrors.acceptedTerms && (
              <p id="terms-error" role="alert" className="text-micro text-red-700 font-medium">
                {fieldErrors.acceptedTerms}
              </p>
            )}
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full min-h-[46px] flex items-center justify-center gap-2 px-xl py-3 text-body-md font-semibold text-on-primary bg-primary rounded-full hover:bg-shade-70 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-ink transition-colors disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
          >
            {loading ? (
              <>
                <svg className="animate-spin h-4 w-4 text-on-primary" fill="none" viewBox="0 0 24 24" aria-hidden="true">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
                </svg>
                <span>Creating workspace...</span>
              </>
            ) : (
              'Create workspace'
            )}
          </button>
        </form>
      </div>
    </AuthShell>
  );
}
