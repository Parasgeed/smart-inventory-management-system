// frontend/src/pages/ResetPasswordPage.jsx
import { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import AuthShell from '../components/auth/AuthShell';
import PasswordField from '../components/auth/PasswordField';
import PasswordStrength from '../components/auth/PasswordStrength';
import StatusBanner from '../components/auth/StatusBanner';
import client from '../api/client';
import { extractErrorMessage, validatePasswordRules } from '../utils/auth';

export default function ResetPasswordPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const token = searchParams.get('token') || '';

  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [fieldErrors, setFieldErrors] = useState({});
  const [formError, setFormError] = useState('');
  const [loading, setLoading] = useState(false);
  const [success, setSuccess] = useState(false);

  useEffect(() => {
    if (!success) return;
    const timer = setTimeout(() => {
      navigate('/login?reset=true', { replace: true });
    }, 2200);
    return () => clearTimeout(timer);
  }, [success, navigate]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setFormError('');

    const errors = {};
    const check = validatePasswordRules(newPassword);
    if (!check.valid) errors.newPassword = check.error;
    if (newPassword !== confirmPassword) {
      errors.confirmPassword = 'Passwords do not match.';
    }

    if (Object.keys(errors).length > 0) {
      setFieldErrors(errors);
      return;
    }

    setFieldErrors({});
    setLoading(true);
    try {
      await client.post('/auth/reset-password', {
        token,
        new_password: newPassword,
      });
      setSuccess(true);
    } catch (err) {
      setFormError(
        extractErrorMessage(
          err,
          'This reset link is invalid or has expired. Please request a new one.'
        )
      );
    } finally {
      setLoading(false);
    }
  };

  if (!token) {
    return (
      <AuthShell
        title="Invalid reset link"
        subtitle="The password reset token is missing from this URL."
        footer={
          <Link to="/login" className="text-caption font-semibold text-ink underline underline-offset-4 hover:text-shade-70">
            ← Back to Sign In
          </Link>
        }
      >
        <div className="space-y-5">
          <StatusBanner variant="error">
            Please open the full link from your password reset email, or request a new link below.
          </StatusBanner>
          <Link
            to="/forgot-password"
            className="w-full min-h-[46px] flex items-center justify-center px-xl py-3 text-body-md font-semibold text-on-primary bg-primary rounded-full hover:bg-shade-70 transition-colors"
          >
            Request new reset link
          </Link>
        </div>
      </AuthShell>
    );
  }

  return (
    <AuthShell
      title={success ? 'Password updated' : 'Choose a new password'}
      subtitle={
        success
          ? 'Redirecting you to Sign In...'
          : 'Create a strong new password for your workspace account.'
      }
      footer={
        <Link to="/login" className="text-caption font-semibold text-ink underline underline-offset-4 hover:text-shade-70">
          ← Back to Sign In
        </Link>
      }
    >
      {success ? (
        <div className="space-y-5">
          <StatusBanner variant="success">
            Your password has been reset successfully. You can now sign in with your new password.
          </StatusBanner>
          <Link
            to="/login?reset=true"
            className="w-full min-h-[46px] flex items-center justify-center px-xl py-3 text-body-md font-semibold text-on-primary bg-primary rounded-full hover:bg-shade-70 transition-colors"
          >
            Sign in now
          </Link>
        </div>
      ) : (
        <div className="space-y-5">
          {formError && <StatusBanner variant="error">{formError}</StatusBanner>}

          <form onSubmit={handleSubmit} className="space-y-4" noValidate>
            <div>
              <PasswordField
                id="new-password"
                name="new_password"
                label="New password"
                autoComplete="new-password"
                required
                value={newPassword}
                onChange={(e) => {
                  setNewPassword(e.target.value);
                  if (fieldErrors.newPassword) {
                    setFieldErrors((prev) => ({ ...prev, newPassword: '' }));
                  }
                }}
                placeholder="Enter a strong password"
                error={fieldErrors.newPassword}
                describedByIds={['reset-password-rules']}
              />
              <PasswordStrength id="reset-password-rules" password={newPassword} />
            </div>

            <PasswordField
              id="confirm-new-password"
              name="confirm_new_password"
              label="Confirm new password"
              autoComplete="new-password"
              required
              value={confirmPassword}
              onChange={(e) => {
                setConfirmPassword(e.target.value);
                if (fieldErrors.confirmPassword) {
                  setFieldErrors((prev) => ({ ...prev, confirmPassword: '' }));
                }
              }}
              placeholder="Re-enter your new password"
              error={fieldErrors.confirmPassword}
            />

            <button
              type="submit"
              disabled={loading}
              className="w-full min-h-[46px] flex items-center justify-center px-xl py-3 text-body-md font-semibold text-on-primary bg-primary rounded-full hover:bg-shade-70 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-ink transition-colors disabled:opacity-50 cursor-pointer"
            >
              {loading ? 'Updating password...' : 'Update password'}
            </button>
          </form>
        </div>
      )}
    </AuthShell>
  );
}
