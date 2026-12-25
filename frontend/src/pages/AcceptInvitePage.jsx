// frontend/src/pages/AcceptInvitePage.jsx
import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import AuthShell from '../components/auth/AuthShell';
import PasswordField from '../components/auth/PasswordField';
import PasswordStrength from '../components/auth/PasswordStrength';
import StatusBanner from '../components/auth/StatusBanner';
import client from '../api/client';
import {
  extractErrorMessage,
  validatePasswordRules,
  validateUsername,
} from '../utils/auth';

export default function AcceptInvitePage() {
  const [searchParams] = useSearchParams();
  const token = searchParams.get('token') || '';

  const [isExistingAccount, setIsExistingAccount] = useState(false);
  const [fullName, setFullName] = useState('');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [fieldErrors, setFieldErrors] = useState({});
  const [formError, setFormError] = useState('');
  const [loading, setLoading] = useState(false);
  const [accepted, setAccepted] = useState(null);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setFormError('');

    const errors = {};
    if (!isExistingAccount) {
      if (!fullName.trim() || fullName.trim().length < 2) {
        errors.fullName = 'Full name is required.';
      }
      const userErr = validateUsername(username);
      if (userErr) errors.username = userErr;
      const pwCheck = validatePasswordRules(password);
      if (!pwCheck.valid) errors.password = pwCheck.error;
      if (password !== confirmPassword) {
        errors.confirmPassword = 'Passwords do not match.';
      }
    }

    if (Object.keys(errors).length > 0) {
      setFieldErrors(errors);
      return;
    }

    setFieldErrors({});
    setLoading(true);

    try {
      const payload = isExistingAccount
        ? { token }
        : {
            token,
            full_name: fullName.trim(),
            username: username.trim(),
            password,
          };

      const res = await client.post('/auth/invitations/accept', payload);
      setAccepted(res.data);
    } catch (err) {
      setFormError(
        extractErrorMessage(
          err,
          'Could not accept this invitation. The link may be invalid, revoked, or expired.'
        )
      );
    } finally {
      setLoading(false);
    }
  };

  if (!token) {
    return (
      <AuthShell
        title="Invalid invitation link"
        subtitle="No invitation token was found in this link."
        footer={
          <Link to="/login" className="text-caption font-semibold text-ink underline underline-offset-4 hover:text-shade-70">
            ← Back to Sign In
          </Link>
        }
      >
        <div className="space-y-5">
          <StatusBanner variant="error">
            Please open the full invitation URL from your email, or ask your workspace admin to send a new invite.
          </StatusBanner>
          <Link
            to="/login"
            className="w-full min-h-[46px] flex items-center justify-center px-xl py-3 text-body-md font-semibold text-on-primary bg-primary rounded-full hover:bg-shade-70 transition-colors"
          >
            Go to Sign In
          </Link>
        </div>
      </AuthShell>
    );
  }

  if (accepted) {
    return (
      <AuthShell
        title="You're in!"
        subtitle="Your workspace invitation has been accepted."
      >
        <div className="space-y-5">
          <StatusBanner variant="success">
            <p className="font-semibold text-ink">
              {accepted.organization_name}
            </p>
            <p className="mt-0.5 text-caption text-ink">
              {accepted.message || `Joined as ${accepted.role_name}.`}
            </p>
          </StatusBanner>

          <dl className="p-4 rounded-md bg-canvas-cream border border-hairline-light space-y-2 text-caption">
            <div className="flex justify-between gap-2">
              <dt className="text-shade-60">Account</dt>
              <dd className="font-medium text-ink truncate">{accepted.email}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-shade-60">Role</dt>
              <dd className="font-semibold text-ink capitalize">{accepted.role_name}</dd>
            </div>
          </dl>

          <Link
            to="/login?invited=true"
            className="w-full min-h-[46px] flex items-center justify-center px-xl py-3 text-body-md font-semibold text-on-primary bg-primary rounded-full hover:bg-shade-70 transition-colors"
          >
            Sign in to workspace
          </Link>
        </div>
      </AuthShell>
    );
  }

  return (
    <AuthShell
      title="Accept workspace invitation"
      subtitle="Complete your profile to join your team on Smart Inventory."
      footer={
        <p className="text-caption text-shade-60">
          Already a member?{' '}
          <Link to="/login" className="font-semibold text-ink underline underline-offset-4 hover:text-shade-70">
            Sign in
          </Link>
        </p>
      }
    >
      <div className="space-y-5">
        {/* Account mode switch */}
        <div className="flex p-1 bg-shade-10 rounded-lg border border-hairline-light" role="group" aria-label="Account type">
          <button
            type="button"
            onClick={() => {
              setIsExistingAccount(false);
              setFieldErrors({});
              setFormError('');
            }}
            aria-pressed={!isExistingAccount}
            className={`flex-1 py-2 text-caption font-semibold rounded-md transition-colors cursor-pointer ${
              !isExistingAccount
                ? 'bg-canvas-light text-ink shadow-sm'
                : 'text-shade-60 hover:text-ink'
            }`}
          >
            New Account
          </button>
          <button
            type="button"
            onClick={() => {
              setIsExistingAccount(true);
              setFieldErrors({});
              setFormError('');
            }}
            aria-pressed={isExistingAccount}
            className={`flex-1 py-2 text-caption font-semibold rounded-md transition-colors cursor-pointer ${
              isExistingAccount
                ? 'bg-canvas-light text-ink shadow-sm'
                : 'text-shade-60 hover:text-ink'
            }`}
          >
            Existing Account
          </button>
        </div>

        {formError && <StatusBanner variant="error">{formError}</StatusBanner>}

        <form onSubmit={handleSubmit} className="space-y-4" noValidate>
          {isExistingAccount ? (
            <StatusBanner variant="info">
              We will link this invitation to your existing Smart Inventory account. Sign in with your current password after accepting.
            </StatusBanner>
          ) : (
            <>
              <div className="space-y-1.5">
                <label htmlFor="invite-full-name" className="block text-caption font-semibold text-ink">
                  Full name
                </label>
                <input
                  id="invite-full-name"
                  name="full_name"
                  type="text"
                  autoComplete="name"
                  required
                  value={fullName}
                  onChange={(e) => {
                    setFullName(e.target.value);
                    if (fieldErrors.fullName) setFieldErrors((prev) => ({ ...prev, fullName: '' }));
                  }}
                  aria-invalid={Boolean(fieldErrors.fullName)}
                  aria-describedby={fieldErrors.fullName ? 'invite-fullname-error' : undefined}
                  placeholder="Jordan Lee"
                  className={`block w-full min-h-[44px] px-3.5 py-2.5 bg-canvas-light border rounded-md text-body-md text-ink placeholder-shade-50 focus:outline-none focus:ring-2 transition-colors ${
                    fieldErrors.fullName
                      ? 'border-red-500 focus:ring-red-500'
                      : 'border-hairline-light hover:border-shade-30 focus:ring-ink'
                  }`}
                />
                {fieldErrors.fullName && (
                  <p id="invite-fullname-error" role="alert" className="text-micro text-red-700 font-medium">
                    {fieldErrors.fullName}
                  </p>
                )}
              </div>

              <div className="space-y-1.5">
                <label htmlFor="invite-username" className="block text-caption font-semibold text-ink">
                  Username
                </label>
                <input
                  id="invite-username"
                  name="username"
                  type="text"
                  autoComplete="username"
                  required
                  value={username}
                  onChange={(e) => {
                    setUsername(e.target.value);
                    if (fieldErrors.username) setFieldErrors((prev) => ({ ...prev, username: '' }));
                  }}
                  aria-invalid={Boolean(fieldErrors.username)}
                  aria-describedby={fieldErrors.username ? 'invite-username-error' : 'invite-username-helper'}
                  placeholder="jordan_lee"
                  className={`block w-full min-h-[44px] px-3.5 py-2.5 bg-canvas-light border rounded-md text-body-md text-ink placeholder-shade-50 focus:outline-none focus:ring-2 transition-colors ${
                    fieldErrors.username
                      ? 'border-red-500 focus:ring-red-500'
                      : 'border-hairline-light hover:border-shade-30 focus:ring-ink'
                  }`}
                />
                {fieldErrors.username ? (
                  <p id="invite-username-error" role="alert" className="text-micro text-red-700 font-medium">
                    {fieldErrors.username}
                  </p>
                ) : (
                  <p id="invite-username-helper" className="text-micro text-shade-60">
                    3–30 letters, numbers, or underscores.
                  </p>
                )}
              </div>

              <div>
                <PasswordField
                  id="invite-password"
                  name="password"
                  label="Create password"
                  autoComplete="new-password"
                  required
                  value={password}
                  onChange={(e) => {
                    setPassword(e.target.value);
                    if (fieldErrors.password) setFieldErrors((prev) => ({ ...prev, password: '' }));
                  }}
                  placeholder="Create a strong password"
                  error={fieldErrors.password}
                  describedByIds={['invite-password-rules']}
                />
                <PasswordStrength id="invite-password-rules" password={password} />
              </div>

              <PasswordField
                id="invite-confirm-password"
                name="confirm_password"
                label="Confirm password"
                autoComplete="new-password"
                required
                value={confirmPassword}
                onChange={(e) => {
                  setConfirmPassword(e.target.value);
                  if (fieldErrors.confirmPassword) {
                    setFieldErrors((prev) => ({ ...prev, confirmPassword: '' }));
                  }
                }}
                placeholder="Re-enter your password"
                error={fieldErrors.confirmPassword}
              />
            </>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full min-h-[46px] flex items-center justify-center px-xl py-3 text-body-md font-semibold text-on-primary bg-primary rounded-full hover:bg-shade-70 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-ink transition-colors disabled:opacity-50 cursor-pointer"
          >
            {loading ? 'Joining workspace...' : 'Accept invitation'}
          </button>
        </form>
      </div>
    </AuthShell>
  );
}
