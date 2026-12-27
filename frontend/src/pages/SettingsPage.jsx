// frontend/src/pages/SettingsPage.jsx
import { useCallback, useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import client from '../api/client';
import { useAuth } from '../context/AuthContext';
import ConfirmModal from '../components/common/ConfirmModal';
import DevLinkCard from '../components/auth/DevLinkCard';
import PasswordField from '../components/auth/PasswordField';
import PasswordStrength from '../components/auth/PasswordStrength';
import StatusBanner from '../components/auth/StatusBanner';
import {
  DEMO_RESTRICTED_MESSAGE,
  dispatchDemoRestricted,
  extractErrorMessage,
  validateEmail,
  validatePasswordRules,
} from '../utils/auth';

const INVITE_ROLES = [
  { value: 'admin', label: 'Admin' },
  { value: 'manager', label: 'Manager' },
  { value: 'staff', label: 'Staff' },
  { value: 'user', label: 'User' },
  { value: 'viewer', label: 'Viewer' },
];

function formatDate(value) {
  if (!value) return '—';
  try {
    return new Date(value).toLocaleDateString(undefined, {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
    });
  } catch {
    return '—';
  }
}

function SettingsPage() {
  const { user: currentUser, isAdmin, isDemo, updateTokens, logoutAll } = useAuth();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();

  const activeTab = searchParams.get('tab') || 'profile';

  const handleTabChange = (tabId) => {
    setError('');
    setSuccess('');
    setSearchParams(tabId === 'profile' ? {} : { tab: tabId }, { replace: true });
  };

  // Settings state
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const [settings, setSettings] = useState({
    org_name: '',
    org_email: '',
    org_phone: '',
    org_address: '',
    currency_symbol: '₹',
    default_tax_rate: '0',
    low_stock_threshold: '5',
    dead_stock_days: '30',
    email_alerts_enabled: 'false',
  });

  // Team & Invitations state (explicit errors, never silently swallow into [])
  const [teamLoading, setTeamLoading] = useState(false);
  const [users, setUsers] = useState([]);
  const [usersError, setUsersError] = useState('');
  const [invitations, setInvitations] = useState([]);
  const [invitationsError, setInvitationsError] = useState('');
  const [roles, setRoles] = useState([]);

  // Invite Modal state
  const [inviteModalOpen, setInviteModalOpen] = useState(false);
  const [inviteForm, setInviteForm] = useState({ email: '', role_name: 'staff' });
  const [inviteError, setInviteError] = useState('');
  const [inviteSubmitting, setInviteSubmitting] = useState(false);
  const [inviteResult, setInviteResult] = useState(null);

  // Edit User Modal state
  const [editModalOpen, setEditModalOpen] = useState(false);
  const [selectedUser, setSelectedUser] = useState(null);
  const [editForm, setEditForm] = useState({ full_name: '', role_id: '', is_active: true });
  const [editError, setEditError] = useState('');
  const [editSubmitting, setEditSubmitting] = useState(false);

  // Accessible Confirmation Modal state
  const [confirmState, setConfirmState] = useState({
    isOpen: false,
    type: null, // 'deactivate-user' | 'revoke-invite' | 'logout-all'
    target: null,
    title: '',
    description: '',
    confirmLabel: 'Confirm',
    loading: false,
  });

  // Change Password state
  const [pwForm, setPwForm] = useState({
    current_password: '',
    new_password: '',
    confirm_password: '',
  });
  const [pwFieldErrors, setPwFieldErrors] = useState({});
  const [pwError, setPwError] = useState('');
  const [pwSuccess, setPwSuccess] = useState('');
  const [pwSubmitting, setPwSubmitting] = useState(false);

  const fetchTeamData = useCallback(async () => {
    if (!isAdmin) return;
    setTeamLoading(true);
    setUsersError('');
    setInvitationsError('');

    const [usersResult, invitesResult, rolesResult] = await Promise.allSettled([
      client.get('/auth/users'),
      client.get('/auth/invitations'),
      client.get('/auth/roles'),
    ]);

    if (usersResult.status === 'fulfilled') {
      setUsers(Array.isArray(usersResult.value.data) ? usersResult.value.data : []);
    } else {
      setUsers([]);
      setUsersError(
        extractErrorMessage(usersResult.reason, 'Failed to load workspace members.')
      );
    }

    if (invitesResult.status === 'fulfilled') {
      setInvitations(Array.isArray(invitesResult.value.data) ? invitesResult.value.data : []);
    } else {
      setInvitations([]);
      setInvitationsError(
        extractErrorMessage(invitesResult.reason, 'Failed to load pending invitations.')
      );
    }

    if (rolesResult.status === 'fulfilled' && Array.isArray(rolesResult.value.data)) {
      setRoles(rolesResult.value.data);
    }

    setTeamLoading(false);
  }, [isAdmin]);

  useEffect(() => {
    let active = true;
    const loadSettings = async () => {
      try {
        const endpoint = isAdmin ? '/settings/' : '/settings/public';
        const settingsRes = await client.get(endpoint);
        if (active && settingsRes.data) {
          setSettings((prev) => ({
            ...prev,
            ...settingsRes.data,
          }));
        }
      } catch (err) {
        if (active) {
          setError(extractErrorMessage(err, 'Failed to load workspace settings.'));
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    };
    loadSettings();
    return () => {
      active = false;
    };
  }, [isAdmin]);

  useEffect(() => {
    if (activeTab !== 'users' || !isAdmin) return;
    let active = true;
    const loadTeam = async () => {
      const [usersResult, invitesResult, rolesResult] = await Promise.allSettled([
        client.get('/auth/users'),
        client.get('/auth/invitations'),
        client.get('/auth/roles'),
      ]);
      if (!active) return;

      if (usersResult.status === 'fulfilled') {
        setUsers(Array.isArray(usersResult.value.data) ? usersResult.value.data : []);
        setUsersError('');
      } else {
        setUsers([]);
        setUsersError(
          extractErrorMessage(usersResult.reason, 'Failed to load workspace members.')
        );
      }

      if (invitesResult.status === 'fulfilled') {
        setInvitations(Array.isArray(invitesResult.value.data) ? invitesResult.value.data : []);
        setInvitationsError('');
      } else {
        setInvitations([]);
        setInvitationsError(
          extractErrorMessage(invitesResult.reason, 'Failed to load pending invitations.')
        );
      }

      if (rolesResult.status === 'fulfilled' && Array.isArray(rolesResult.value.data)) {
        setRoles(rolesResult.value.data);
      }
      setTeamLoading(false);
    };
    loadTeam();
    return () => {
      active = false;
    };
  }, [activeTab, isAdmin]);

  // Escape key closes custom modals
  useEffect(() => {
    const handleKeyDown = (event) => {
      if (event.key !== 'Escape') return;
      if (confirmState.isOpen) return; // ConfirmModal handles its own Escape
      if (inviteModalOpen && !inviteSubmitting) setInviteModalOpen(false);
      if (editModalOpen && !editSubmitting) setEditModalOpen(false);
    };
    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [confirmState.isOpen, inviteModalOpen, inviteSubmitting, editModalOpen, editSubmitting]);

  const handleInputChange = (e) => {
    const { name, value, type, checked } = e.target;
    setSettings((prev) => ({
      ...prev,
      [name]: type === 'checkbox' ? (checked ? 'true' : 'false') : value,
    }));
  };

  const handleSaveSettings = async (e) => {
    e.preventDefault();
    if (isDemo) {
      dispatchDemoRestricted();
      return;
    }
    if (!isAdmin) return;
    setSaving(true);
    setError('');
    setSuccess('');

    try {
      await client.put('/settings/', { settings });
      setSuccess('Settings saved successfully.');
      setTimeout(() => setSuccess(''), 3500);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to save settings.'));
    } finally {
      setSaving(false);
    }
  };

  // Invite Member Handlers
  const openInviteModal = () => {
    if (isDemo) {
      dispatchDemoRestricted();
      return;
    }
    setInviteForm({ email: '', role_name: 'staff' });
    setInviteError('');
    setInviteResult(null);
    setInviteModalOpen(true);
  };

  const handleInviteSubmit = async (e) => {
    e.preventDefault();
    setInviteError('');

    const emailErr = validateEmail(inviteForm.email);
    if (emailErr) {
      setInviteError(emailErr);
      return;
    }

    setInviteSubmitting(true);
    try {
      const res = await client.post('/auth/invitations', {
        email: inviteForm.email.trim(),
        role_name: inviteForm.role_name,
      });
      setInviteResult(res.data);
      setSuccess(`Invitation sent to ${inviteForm.email.trim()}. Please ask them to check their inbox and spam folder.`);
      fetchTeamData();
    } catch (err) {
      setInviteError(extractErrorMessage(err, 'Failed to send invitation.'));
    } finally {
      setInviteSubmitting(false);
    }
  };

  // Edit Member Handlers
  const openEditModal = (member) => {
    setSelectedUser(member);
    setEditError('');
    const matchedRole = roles.find(
      (r) => r.id === member.role_id || r.name?.toLowerCase() === member.role_name?.toLowerCase()
    );
    setEditForm({
      full_name: member.full_name || '',
      role_id: matchedRole ? String(matchedRole.id) : member.role_id ? String(member.role_id) : '',
      is_active: Boolean(member.is_active),
    });
    setEditModalOpen(true);
  };

  const handleEditUserSubmit = async (e) => {
    e.preventDefault();
    if (!selectedUser) return;
    setEditError('');
    setEditSubmitting(true);

    try {
      const payload = {
        full_name: editForm.full_name.trim() || undefined,
        role_id: editForm.role_id ? Number(editForm.role_id) : undefined,
        is_active: editForm.is_active,
      };
      await client.put(`/auth/users/${selectedUser.id}`, payload);
      setEditModalOpen(false);
      setSelectedUser(null);
      setSuccess('Team member updated successfully.');
      fetchTeamData();
      setTimeout(() => setSuccess(''), 3500);
    } catch (err) {
      setEditError(extractErrorMessage(err, 'Failed to update team member.'));
    } finally {
      setEditSubmitting(false);
    }
  };

  // Accessible confirmation actions
  const requestDeactivateUser = (member) => {
    if (isDemo) {
      dispatchDemoRestricted();
      return;
    }
    setConfirmState({
      isOpen: true,
      type: 'deactivate-user',
      target: member,
      title: `Deactivate ${member.full_name || member.username}?`,
      description: `This will deactivate ${member.email}'s access to your workspace. Their historical audit trail will remain preserved.`,
      confirmLabel: 'Deactivate member',
      loading: false,
    });
  };

  const requestRevokeInvite = (invite) => {
    if (isDemo) {
      dispatchDemoRestricted();
      return;
    }
    setConfirmState({
      isOpen: true,
      type: 'revoke-invite',
      target: invite,
      title: 'Revoke invitation?',
      description: `The invitation sent to ${invite.email} will no longer work and cannot be accepted.`,
      confirmLabel: 'Revoke invitation',
      loading: false,
    });
  };

  const requestLogoutAll = () => {
    if (isDemo) {
      dispatchDemoRestricted();
      return;
    }
    setConfirmState({
      isOpen: true,
      type: 'logout-all',
      target: null,
      title: 'Sign out of all devices?',
      description: 'This will revoke every active session across all browsers and devices, including this one.',
      confirmLabel: 'Sign out everywhere',
      loading: false,
    });
  };

  const closeConfirm = () => {
    setConfirmState((prev) => ({ ...prev, isOpen: false, loading: false, target: null, type: null }));
  };

  const handleConfirmAction = async () => {
    const { type, target } = confirmState;
    setConfirmState((prev) => ({ ...prev, loading: true }));
    setError('');
    setSuccess('');

    try {
      if (type === 'deactivate-user' && target) {
        await client.delete(`/auth/users/${target.id}`);
        setSuccess(`${target.full_name || target.username} has been deactivated.`);
        fetchTeamData();
      } else if (type === 'revoke-invite' && target) {
        await client.delete(`/auth/invitations/${target.id}`);
        setSuccess(`Invitation for ${target.email} was revoked.`);
        fetchTeamData();
      } else if (type === 'logout-all') {
        await logoutAll();
        closeConfirm();
        navigate('/login', { replace: true });
        return;
      }
      closeConfirm();
      setTimeout(() => setSuccess(''), 3500);
    } catch (err) {
      closeConfirm();
      setError(extractErrorMessage(err, 'Action could not be completed. Please try again.'));
    }
  };

  // Change Password Handler
  const handleChangePassword = async (e) => {
    e.preventDefault();
    if (isDemo) {
      dispatchDemoRestricted();
      return;
    }
    setPwError('');
    setPwSuccess('');

    const errors = {};
    if (!pwForm.current_password) {
      errors.current_password = 'Current password is required.';
    }
    const check = validatePasswordRules(pwForm.new_password);
    if (!check.valid) {
      errors.new_password = check.error;
    }
    if (pwForm.new_password !== pwForm.confirm_password) {
      errors.confirm_password = 'New passwords do not match.';
    }

    if (Object.keys(errors).length > 0) {
      setPwFieldErrors(errors);
      return;
    }

    setPwFieldErrors({});
    setPwSubmitting(true);

    try {
      const res = await client.post('/auth/change-password', {
        current_password: pwForm.current_password,
        new_password: pwForm.new_password,
      });
      if (res.data?.access_token) {
        updateTokens(res.data);
      }
      setPwForm({ current_password: '', new_password: '', confirm_password: '' });
      setPwSuccess('Your password has been updated and your session refreshed.');
    } catch (err) {
      setPwError(
        extractErrorMessage(err, 'Could not update your password. Please check your current password.')
      );
    } finally {
      setPwSubmitting(false);
    }
  };

  const tabs = [
    { id: 'profile', label: 'Organization Profile' },
    { id: 'preferences', label: 'General Preferences' },
    ...(isAdmin ? [{ id: 'notifications', label: 'Notifications' }] : []),
    ...(isAdmin ? [{ id: 'users', label: 'Team & Invitations' }] : []),
    { id: 'security', label: 'Security & Password' },
  ];

  const availableInviteRoles =
    roles.length > 0
      ? roles.filter((r) => r.name?.toLowerCase() !== 'owner').map((r) => ({
          value: r.name,
          label: r.name.charAt(0).toUpperCase() + r.name.slice(1),
        }))
      : INVITE_ROLES;

  const pendingInvites = invitations.filter(
    (inv) => !inv.status || inv.status.toLowerCase() === 'pending'
  );

  if (loading) {
    return (
      <div className="flex justify-center items-center h-96" role="status">
        <div className="flex flex-col items-center gap-3 text-shade-60">
          <svg className="animate-spin h-8 w-8 text-ink" fill="none" viewBox="0 0 24 24" aria-hidden="true">
            <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
            <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
          </svg>
          <span className="text-caption">Loading settings...</span>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6 font-sans max-w-6xl">
      <div>
        <h2 className="text-heading-xl font-display font-medium text-ink tracking-tight">
          Settings
        </h2>
        <p className="text-caption text-shade-60 mt-1">
          {isAdmin
            ? 'Manage your workspace profile, preferences, team invitations, and account security.'
            : 'View workspace preferences and manage your personal password and sessions.'}
        </p>
      </div>

      {/* Tabs */}
      <div className="flex gap-6 border-b border-hairline-light overflow-x-auto" role="tablist" aria-label="Settings sections">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={activeTab === tab.id}
            onClick={() => handleTabChange(tab.id)}
            className={`py-3 text-caption font-medium border-b-2 transition-colors cursor-pointer whitespace-nowrap focus:outline-none focus:text-ink ${
              activeTab === tab.id
                ? 'border-primary text-ink font-semibold'
                : 'border-transparent text-shade-60 hover:text-ink'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {error && <StatusBanner variant="error">{error}</StatusBanner>}
      {success && <StatusBanner variant="success">{success}</StatusBanner>}

      <div className="bg-canvas-light p-6 sm:p-8 rounded-xl border border-hairline-light shadow-[0_8px_8px_rgba(0,0,0,0.02),_0_0_0_1px_rgba(0,0,0,0.02)]">
        {/* ORGANIZATION PROFILE TAB */}
        {activeTab === 'profile' && (
          <form onSubmit={handleSaveSettings} className="space-y-6">
            <div className="flex items-center justify-between gap-2 border-b border-hairline-light pb-3">
              <h3 className="font-display text-heading-md font-medium text-ink">
                Organization Profile
              </h3>
              {!isAdmin && (
                <span className="px-2.5 py-0.5 rounded-full text-micro font-medium bg-shade-10 text-shade-70">
                  Read-only
                </span>
              )}
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              <div className="space-y-1.5">
                <label htmlFor="org_name" className="text-caption font-semibold block text-ink">
                  Organization Name
                </label>
                <input
                  id="org_name"
                  type="text"
                  name="org_name"
                  disabled={!isAdmin}
                  value={settings.org_name || currentUser?.organization_name || ''}
                  onChange={handleInputChange}
                  placeholder="e.g. Acme Corp"
                  className="min-h-[44px] px-3.5 py-2 bg-canvas-light border border-hairline-light rounded-md w-full text-ink placeholder-shade-50 focus:outline-none focus:ring-2 focus:ring-ink disabled:bg-canvas-cream disabled:text-shade-60"
                />
              </div>

              <div className="space-y-1.5">
                <label htmlFor="org_email" className="text-caption font-semibold block text-ink">
                  Contact Email
                </label>
                <input
                  id="org_email"
                  type="email"
                  name="org_email"
                  disabled={!isAdmin}
                  value={settings.org_email || ''}
                  onChange={handleInputChange}
                  placeholder="e.g. contact@acmecorp.com"
                  className="min-h-[44px] px-3.5 py-2 bg-canvas-light border border-hairline-light rounded-md w-full text-ink placeholder-shade-50 focus:outline-none focus:ring-2 focus:ring-ink disabled:bg-canvas-cream disabled:text-shade-60"
                />
              </div>

              <div className="space-y-1.5">
                <label htmlFor="org_phone" className="text-caption font-semibold block text-ink">
                  Phone Number
                </label>
                <input
                  id="org_phone"
                  type="text"
                  name="org_phone"
                  disabled={!isAdmin}
                  value={settings.org_phone || ''}
                  onChange={handleInputChange}
                  placeholder="e.g. +91 98765 43210"
                  className="min-h-[44px] px-3.5 py-2 bg-canvas-light border border-hairline-light rounded-md w-full text-ink placeholder-shade-50 focus:outline-none focus:ring-2 focus:ring-ink disabled:bg-canvas-cream disabled:text-shade-60"
                />
              </div>

              <div className="space-y-1.5 md:col-span-2">
                <label htmlFor="org_address" className="text-caption font-semibold block text-ink">
                  Address
                </label>
                <textarea
                  id="org_address"
                  name="org_address"
                  disabled={!isAdmin}
                  value={settings.org_address || ''}
                  onChange={handleInputChange}
                  rows={3}
                  placeholder="Enter full business address..."
                  className="px-3.5 py-2.5 bg-canvas-light border border-hairline-light rounded-md w-full text-ink placeholder-shade-50 focus:outline-none focus:ring-2 focus:ring-ink resize-none disabled:bg-canvas-cream disabled:text-shade-60"
                />
              </div>
            </div>

            {isAdmin && (
              <div className="flex justify-end pt-4 border-t border-hairline-light">
                <button
                  type="submit"
                  disabled={saving}
                  className="min-h-[44px] px-xl py-2.5 text-caption font-semibold text-on-primary bg-primary rounded-full hover:bg-shade-70 transition-colors disabled:opacity-50 cursor-pointer"
                >
                  {saving ? 'Saving...' : 'Save Profile'}
                </button>
              </div>
            )}
          </form>
        )}

        {/* GENERAL PREFERENCES TAB */}
        {activeTab === 'preferences' && (
          <form onSubmit={handleSaveSettings} className="space-y-6">
            <div className="flex items-center justify-between gap-2 border-b border-hairline-light pb-3">
              <h3 className="font-display text-heading-md font-medium text-ink">
                General Preferences
              </h3>
              {!isAdmin && (
                <span className="px-2.5 py-0.5 rounded-full text-micro font-medium bg-shade-10 text-shade-70">
                  Read-only
                </span>
              )}
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              <div className="space-y-1.5">
                <label htmlFor="currency_symbol" className="text-caption font-semibold block text-ink">
                  Currency Symbol
                </label>
                <input
                  id="currency_symbol"
                  type="text"
                  name="currency_symbol"
                  disabled={!isAdmin}
                  value={settings.currency_symbol || ''}
                  onChange={handleInputChange}
                  className="min-h-[44px] px-3.5 py-2 bg-canvas-light border border-hairline-light rounded-md w-full focus:outline-none focus:ring-2 focus:ring-ink font-mono disabled:bg-canvas-cream disabled:text-shade-60"
                />
              </div>

              <div className="space-y-1.5">
                <label htmlFor="default_tax_rate" className="text-caption font-semibold block text-ink">
                  Default Tax Rate (%)
                </label>
                <input
                  id="default_tax_rate"
                  type="number"
                  name="default_tax_rate"
                  min="0"
                  step="0.01"
                  disabled={!isAdmin}
                  value={settings.default_tax_rate || ''}
                  onChange={handleInputChange}
                  className="min-h-[44px] px-3.5 py-2 bg-canvas-light border border-hairline-light rounded-md w-full focus:outline-none focus:ring-2 focus:ring-ink font-mono disabled:bg-canvas-cream disabled:text-shade-60"
                />
              </div>
            </div>

            {isAdmin && (
              <div className="flex justify-end pt-4 border-t border-hairline-light">
                <button
                  type="submit"
                  disabled={saving}
                  className="min-h-[44px] px-xl py-2.5 text-caption font-semibold text-on-primary bg-primary rounded-full hover:bg-shade-70 transition-colors disabled:opacity-50 cursor-pointer"
                >
                  {saving ? 'Saving...' : 'Save Preferences'}
                </button>
              </div>
            )}
          </form>
        )}

        {/* NOTIFICATIONS TAB (ADMIN ONLY) */}
        {activeTab === 'notifications' && isAdmin && (
          <form onSubmit={handleSaveSettings} className="space-y-6">
            <h3 className="font-display text-heading-md font-medium text-ink border-b border-hairline-light pb-3">
              Notification Configurations
            </h3>

            <div className="space-y-6">
              <div className="flex items-center gap-3">
                <input
                  type="checkbox"
                  id="email_alerts_enabled"
                  name="email_alerts_enabled"
                  checked={settings.email_alerts_enabled === 'true'}
                  onChange={handleInputChange}
                  className="w-4 h-4 text-ink focus:ring-ink border-shade-40 rounded cursor-pointer"
                />
                <label htmlFor="email_alerts_enabled" className="text-body-md font-medium text-ink cursor-pointer">
                  Enable Email Alerts for Low Stock
                </label>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-6 pt-4 border-t border-hairline-light">
                <div className="space-y-1.5">
                  <label htmlFor="low_stock_threshold" className="text-caption font-semibold block text-ink">
                    Global Low Stock Threshold
                  </label>
                  <input
                    id="low_stock_threshold"
                    type="number"
                    name="low_stock_threshold"
                    min="1"
                    value={settings.low_stock_threshold || ''}
                    onChange={handleInputChange}
                    className="min-h-[44px] px-3.5 py-2 bg-canvas-light border border-hairline-light rounded-md w-full focus:outline-none focus:ring-2 focus:ring-ink font-mono"
                  />
                  <p className="text-micro text-shade-60">
                    Default reorder level when creating new products.
                  </p>
                </div>

                <div className="space-y-1.5">
                  <label htmlFor="dead_stock_days" className="text-caption font-semibold block text-ink">
                    Dead Stock Analysis Window (Days)
                  </label>
                  <input
                    id="dead_stock_days"
                    type="number"
                    name="dead_stock_days"
                    min="1"
                    value={settings.dead_stock_days || ''}
                    onChange={handleInputChange}
                    className="min-h-[44px] px-3.5 py-2 bg-canvas-light border border-hairline-light rounded-md w-full focus:outline-none focus:ring-2 focus:ring-ink font-mono"
                  />
                  <p className="text-micro text-shade-60">
                    Used on the dashboard to identify slow-moving items.
                  </p>
                </div>
              </div>
            </div>

            <div className="flex justify-end pt-4 border-t border-hairline-light">
              <button
                type="submit"
                disabled={saving || !isAdmin || isDemo}
                title={isDemo ? DEMO_RESTRICTED_MESSAGE : undefined}
                className="min-h-[44px] px-xl py-2.5 text-caption font-semibold text-on-primary bg-primary rounded-full hover:bg-shade-70 transition-colors disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
              >
                {saving ? 'Saving...' : 'Save Configurations'}
              </button>
            </div>
          </form>
        )}

        {/* TEAM & INVITATIONS TAB (ADMIN ONLY) */}
        {activeTab === 'users' && isAdmin && (
          <div className="space-y-8">
            {/* Active Members */}
            <section className="space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 border-b border-hairline-light pb-3">
                <div>
                  <h3 className="font-display text-heading-md font-medium text-ink">
                    Team Members
                  </h3>
                  <p className="text-micro text-shade-60 mt-0.5">
                    Manage roles, email verification status, and access for your workspace.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={openInviteModal}
                  className="min-h-[44px] inline-flex items-center justify-center px-xl py-2 text-caption font-semibold text-on-primary bg-primary rounded-full hover:bg-shade-70 transition-colors cursor-pointer"
                >
                  + Invite Member
                </button>
              </div>

              {usersError && (
                <StatusBanner variant="error">
                  <div className="flex items-center justify-between gap-3 flex-wrap">
                    <span>{usersError}</span>
                    <button
                      type="button"
                      onClick={fetchTeamData}
                      className="text-caption font-semibold underline underline-offset-2 cursor-pointer"
                    >
                      Retry
                    </button>
                  </div>
                </StatusBanner>
              )}

              {teamLoading ? (
                <div className="py-10 text-center text-caption text-shade-60" role="status">
                  Loading team members...
                </div>
              ) : !usersError && users.length === 0 ? (
                <div className="py-10 text-center text-caption text-shade-60 border border-dashed border-hairline-light rounded-lg">
                  No members found in this workspace yet.
                </div>
              ) : (
                !usersError && (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left border-collapse">
                      <thead>
                        <tr className="border-b border-hairline-light text-micro font-semibold text-shade-60 bg-canvas-cream/60">
                          <th className="py-3 px-4">Member</th>
                          <th className="py-3 px-4">Role</th>
                          <th className="py-3 px-4">Email Verified</th>
                          <th className="py-3 px-4">Status</th>
                          <th className="py-3 px-4">Last Login</th>
                          <th className="py-3 px-4 text-right">Actions</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-hairline-light text-caption text-ink">
                        {users.map((member) => {
                          const isSelf = member.id === currentUser?.id;
                          const isOwnerMember = member.role_name?.toLowerCase() === 'owner';
                          return (
                            <tr key={member.id} className="hover:bg-canvas-cream/40">
                              <td className="py-3 px-4">
                                <p className="font-semibold text-ink">
                                  {member.full_name || member.username}
                                  {isSelf && (
                                    <span className="ml-2 text-[11px] font-medium text-shade-60">(You)</span>
                                  )}
                                </p>
                                <p className="text-micro text-shade-60">{member.email}</p>
                              </td>
                              <td className="py-3 px-4">
                                <span
                                  className={`inline-flex px-2.5 py-0.5 text-[11px] font-semibold rounded-full capitalize ${
                                    isOwnerMember || member.role_name?.toLowerCase() === 'admin'
                                      ? 'bg-aloe-10 text-ink'
                                      : 'bg-shade-10 text-shade-70'
                                  }`}
                                >
                                  {member.role_name || 'Member'}
                                </span>
                              </td>
                              <td className="py-3 px-4">
                                <span
                                  className={`inline-flex items-center px-2.5 py-0.5 text-[11px] font-semibold rounded-full ${
                                    member.email_verified
                                      ? 'bg-pistachio-10 text-green-900'
                                      : 'bg-amber-50 text-amber-900 border border-amber-200'
                                  }`}
                                >
                                  {member.email_verified ? 'Verified' : 'Unverified'}
                                </span>
                              </td>
                              <td className="py-3 px-4">
                                <span
                                  className={`inline-flex items-center px-2.5 py-0.5 text-[11px] font-semibold rounded-full ${
                                    member.is_active
                                      ? 'bg-pistachio-10 text-green-900'
                                      : 'bg-red-50 text-red-800 border border-red-200'
                                  }`}
                                >
                                  {member.is_active ? 'Active' : 'Inactive'}
                                </span>
                              </td>
                              <td className="py-3 px-4 text-shade-60 whitespace-nowrap">
                                {formatDate(member.last_login_at)}
                              </td>
                              <td className="py-3 px-4 text-right whitespace-nowrap space-x-3">
                                <button
                                  type="button"
                                  onClick={() => openEditModal(member)}
                                  className="text-ink hover:text-shade-70 font-semibold text-micro underline underline-offset-2 cursor-pointer"
                                >
                                  Edit
                                </button>
                                {!isSelf && !isOwnerMember && member.is_active && (
                                  <button
                                    type="button"
                                    onClick={() => requestDeactivateUser(member)}
                                    className="text-red-700 hover:text-red-900 font-semibold text-micro underline underline-offset-2 cursor-pointer"
                                  >
                                    Deactivate
                                  </button>
                                )}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )
              )}
            </section>

            {/* Pending Invitations */}
            <section className="space-y-4 pt-4 border-t border-hairline-light">
              <div>
                <h3 className="font-display text-heading-md font-medium text-ink">
                  Pending Invitations
                </h3>
                <p className="text-micro text-shade-60 mt-0.5">
                  Invitations awaiting acceptance before they expire.
                </p>
              </div>

              {invitationsError && (
                <StatusBanner variant="error">
                  <div className="flex items-center justify-between gap-3 flex-wrap">
                    <span>{invitationsError}</span>
                    <button
                      type="button"
                      onClick={fetchTeamData}
                      className="text-caption font-semibold underline underline-offset-2 cursor-pointer"
                    >
                      Retry
                    </button>
                  </div>
                </StatusBanner>
              )}

              {!teamLoading && !invitationsError && pendingInvites.length === 0 ? (
                <div className="py-8 text-center text-caption text-shade-60 border border-dashed border-hairline-light rounded-lg">
                  No pending invitations. Invite teammates using the button above.
                </div>
              ) : (
                !invitationsError &&
                pendingInvites.length > 0 && (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left border-collapse">
                      <thead>
                        <tr className="border-b border-hairline-light text-micro font-semibold text-shade-60 bg-canvas-cream/60">
                          <th className="py-3 px-4">Email</th>
                          <th className="py-3 px-4">Role</th>
                          <th className="py-3 px-4">Status</th>
                          <th className="py-3 px-4">Expires</th>
                          <th className="py-3 px-4 text-right">Actions</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-hairline-light text-caption text-ink">
                        {pendingInvites.map((invite) => (
                          <tr key={invite.id} className="hover:bg-canvas-cream/40">
                            <td className="py-3 px-4 font-medium">{invite.email}</td>
                            <td className="py-3 px-4">
                              <span className="inline-flex px-2.5 py-0.5 text-[11px] font-semibold rounded-full bg-shade-10 text-shade-70 capitalize">
                                {invite.role_name}
                              </span>
                            </td>
                            <td className="py-3 px-4">
                              <span className="inline-flex px-2.5 py-0.5 text-[11px] font-semibold rounded-full bg-amber-50 text-amber-900 border border-amber-200 capitalize">
                                {invite.status || 'Pending'}
                              </span>
                            </td>
                            <td className="py-3 px-4 text-shade-60 whitespace-nowrap">
                              {formatDate(invite.expires_at)}
                            </td>
                            <td className="py-3 px-4 text-right">
                              <button
                                type="button"
                                onClick={() => requestRevokeInvite(invite)}
                                className="text-red-700 hover:text-red-900 font-semibold text-micro underline underline-offset-2 cursor-pointer"
                              >
                                Revoke
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )
              )}
            </section>
          </div>
        )}

        {/* SECURITY & PASSWORD TAB */}
        {activeTab === 'security' && (
          <div className="space-y-8 max-w-lg">
            <section className="space-y-5">
              <div className="border-b border-hairline-light pb-3">
                <h3 className="font-display text-heading-md font-medium text-ink">
                  Change Password
                </h3>
                <p className="text-micro text-shade-60 mt-0.5">
                  Choose a strong password that you do not use elsewhere.
                </p>
              </div>

              {pwError && <StatusBanner variant="error">{pwError}</StatusBanner>}
              {pwSuccess && <StatusBanner variant="success">{pwSuccess}</StatusBanner>}

              <form onSubmit={handleChangePassword} className="space-y-4" noValidate>
                <PasswordField
                  id="current_password"
                  name="current_password"
                  label="Current password"
                  autoComplete="current-password"
                  required
                  value={pwForm.current_password}
                  onChange={(e) => {
                    setPwForm((prev) => ({ ...prev, current_password: e.target.value }));
                    if (pwFieldErrors.current_password) {
                      setPwFieldErrors((prev) => ({ ...prev, current_password: '' }));
                    }
                  }}
                  placeholder="Enter current password"
                  error={pwFieldErrors.current_password}
                />

                <div>
                  <PasswordField
                    id="settings_new_password"
                    name="new_password"
                    label="New password"
                    autoComplete="new-password"
                    required
                    value={pwForm.new_password}
                    onChange={(e) => {
                      setPwForm((prev) => ({ ...prev, new_password: e.target.value }));
                      if (pwFieldErrors.new_password) {
                        setPwFieldErrors((prev) => ({ ...prev, new_password: '' }));
                      }
                    }}
                    placeholder="Enter new password"
                    error={pwFieldErrors.new_password}
                    describedByIds={['settings-password-rules']}
                  />
                  <PasswordStrength id="settings-password-rules" password={pwForm.new_password} />
                </div>

                <PasswordField
                  id="settings_confirm_password"
                  name="confirm_password"
                  label="Confirm new password"
                  autoComplete="new-password"
                  required
                  value={pwForm.confirm_password}
                  onChange={(e) => {
                    setPwForm((prev) => ({ ...prev, confirm_password: e.target.value }));
                    if (pwFieldErrors.confirm_password) {
                      setPwFieldErrors((prev) => ({ ...prev, confirm_password: '' }));
                    }
                  }}
                  placeholder="Re-enter new password"
                  error={pwFieldErrors.confirm_password}
                />

                <div className="pt-2">
                  <button
                    type="submit"
                    disabled={pwSubmitting || isDemo}
                    title={isDemo ? DEMO_RESTRICTED_MESSAGE : undefined}
                    className="min-h-[44px] px-xl py-2.5 text-caption font-semibold text-on-primary bg-primary rounded-full hover:bg-shade-70 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-ink transition-colors disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
                  >
                    {pwSubmitting ? 'Updating password...' : 'Update Password'}
                  </button>
                </div>
              </form>
            </section>

            <section className="pt-6 border-t border-hairline-light space-y-3">
              <h4 className="text-body-md font-semibold text-ink">Active Sessions</h4>
              <p className="text-caption text-shade-60 leading-relaxed">
                Signed in on another device you don’t recognize? You can sign out of every active session immediately.
              </p>
              <button
                type="button"
                onClick={requestLogoutAll}
                aria-disabled={isDemo}
                title={isDemo ? DEMO_RESTRICTED_MESSAGE : undefined}
                className={`min-h-[44px] px-xl py-2.5 text-caption font-semibold text-red-700 bg-canvas-light border border-red-300 rounded-full transition-colors cursor-pointer ${isDemo ? 'opacity-60' : 'hover:bg-red-50'}`}
              >
                Sign out of all devices
              </button>
            </section>
          </div>
        )}
      </div>

      {/* INVITE MEMBER MODAL */}
      {inviteModalOpen && (
        <div
          className="fixed inset-0 bg-black/50 backdrop-blur-[2px] flex items-center justify-center p-4 z-50 animate-fadeIn"
          onClick={() => !inviteSubmitting && setInviteModalOpen(false)}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="invite-modal-title"
            className="bg-canvas-light rounded-xl border border-hairline-light max-w-md w-full p-6 shadow-2xl space-y-5"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex justify-between items-center border-b border-hairline-light pb-3">
              <h3 id="invite-modal-title" className="font-display text-heading-md font-medium text-ink">
                Invite Team Member
              </h3>
              <button
                type="button"
                onClick={() => setInviteModalOpen(false)}
                aria-label="Close modal"
                className="w-8 h-8 flex items-center justify-center rounded-md text-shade-60 hover:text-ink hover:bg-canvas-cream cursor-pointer"
              >
                ✕
              </button>
            </div>

            {inviteResult ? (
              <div className="space-y-4">
                <StatusBanner variant="success">
                  Invitation created for <span className="font-semibold">{inviteResult.email}</span> as{' '}
                  <span className="font-semibold capitalize">{inviteResult.role_name}</span>.
                </StatusBanner>
                {inviteResult.dev_invite_url && (
                  <DevLinkCard url={inviteResult.dev_invite_url} label="Invitation link" />
                )}
                <div className="flex justify-end gap-3 pt-2">
                  <button
                    type="button"
                    onClick={() => {
                      setInviteResult(null);
                      setInviteForm({ email: '', role_name: 'staff' });
                    }}
                    className="min-h-[44px] px-xl py-2 rounded-full border border-hairline-light text-caption font-semibold text-ink hover:bg-canvas-cream cursor-pointer"
                  >
                    Invite another
                  </button>
                  <button
                    type="button"
                    onClick={() => setInviteModalOpen(false)}
                    className="min-h-[44px] px-xl py-2 rounded-full bg-primary hover:bg-shade-70 text-on-primary text-caption font-semibold cursor-pointer"
                  >
                    Done
                  </button>
                </div>
              </div>
            ) : (
              <form onSubmit={handleInviteSubmit} className="space-y-4" noValidate>
                {inviteError && <StatusBanner variant="error">{inviteError}</StatusBanner>}

                <div className="space-y-1.5">
                  <label htmlFor="invite-email" className="text-caption font-semibold text-ink block">
                    Work email
                  </label>
                  <input
                    id="invite-email"
                    required
                    type="email"
                    value={inviteForm.email}
                    onChange={(e) => setInviteForm((prev) => ({ ...prev, email: e.target.value }))}
                    placeholder="colleague@company.com"
                    className="w-full min-h-[44px] px-3.5 py-2 bg-canvas-light border border-hairline-light rounded-md text-ink placeholder-shade-50 focus:outline-none focus:ring-2 focus:ring-ink"
                  />
                </div>

                <div className="space-y-1.5">
                  <label htmlFor="invite-role" className="text-caption font-semibold text-ink block">
                    Role
                  </label>
                  <select
                    id="invite-role"
                    value={inviteForm.role_name}
                    onChange={(e) => setInviteForm((prev) => ({ ...prev, role_name: e.target.value }))}
                    className="w-full min-h-[44px] px-3.5 py-2 bg-canvas-light border border-hairline-light rounded-md text-ink focus:outline-none focus:ring-2 focus:ring-ink"
                  >
                    {availableInviteRoles.map((r) => (
                      <option key={r.value} value={r.value}>
                        {r.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="flex flex-col-reverse sm:flex-row sm:justify-end gap-3 pt-3 border-t border-hairline-light">
                  <button
                    type="button"
                    disabled={inviteSubmitting}
                    onClick={() => setInviteModalOpen(false)}
                    className="min-h-[44px] px-xl py-2 rounded-full border border-hairline-light text-caption font-semibold text-ink hover:bg-canvas-cream cursor-pointer"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={inviteSubmitting}
                    className="min-h-[44px] px-xl py-2 rounded-full bg-primary hover:bg-shade-70 text-on-primary text-caption font-semibold cursor-pointer disabled:opacity-50"
                  >
                    {inviteSubmitting ? 'Sending...' : 'Send Invitation'}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}

      {/* EDIT MEMBER MODAL */}
      {editModalOpen && selectedUser && (
        <div
          className="fixed inset-0 bg-black/50 backdrop-blur-[2px] flex items-center justify-center p-4 z-50 animate-fadeIn"
          onClick={() => !editSubmitting && setEditModalOpen(false)}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="edit-member-title"
            className="bg-canvas-light rounded-xl border border-hairline-light max-w-md w-full p-6 shadow-2xl space-y-5"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex justify-between items-center border-b border-hairline-light pb-3">
              <h3 id="edit-member-title" className="font-display text-heading-md font-medium text-ink">
                Edit Member
              </h3>
              <button
                type="button"
                onClick={() => setEditModalOpen(false)}
                aria-label="Close modal"
                className="w-8 h-8 flex items-center justify-center rounded-md text-shade-60 hover:text-ink hover:bg-canvas-cream cursor-pointer"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleEditUserSubmit} className="space-y-4">
              {editError && <StatusBanner variant="error">{editError}</StatusBanner>}

              <div className="p-3 rounded-md bg-canvas-cream border border-hairline-light text-caption">
                <p className="font-semibold text-ink">{selectedUser.username}</p>
                <p className="text-micro text-shade-60">{selectedUser.email}</p>
              </div>

              <div className="space-y-1.5">
                <label htmlFor="edit-full-name" className="text-caption font-semibold text-ink block">
                  Full name
                </label>
                <input
                  id="edit-full-name"
                  type="text"
                  value={editForm.full_name}
                  onChange={(e) => setEditForm((prev) => ({ ...prev, full_name: e.target.value }))}
                  className="w-full min-h-[44px] px-3.5 py-2 bg-canvas-light border border-hairline-light rounded-md text-ink focus:outline-none focus:ring-2 focus:ring-ink"
                />
              </div>

              {roles.length > 0 && (
                <div className="space-y-1.5">
                  <label htmlFor="edit-role" className="text-caption font-semibold text-ink block">
                    Role
                  </label>
                  <select
                    id="edit-role"
                    value={editForm.role_id}
                    onChange={(e) => setEditForm((prev) => ({ ...prev, role_id: e.target.value }))}
                    className="w-full min-h-[44px] px-3.5 py-2 bg-canvas-light border border-hairline-light rounded-md text-ink focus:outline-none focus:ring-2 focus:ring-ink"
                  >
                    <option value="">Select Role</option>
                    {roles.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.name}
                      </option>
                    ))}
                  </select>
                </div>
              )}

              {selectedUser.id !== currentUser?.id && (
                <label className="flex items-center gap-2.5 cursor-pointer pt-1">
                  <input
                    type="checkbox"
                    checked={editForm.is_active}
                    onChange={(e) => setEditForm((prev) => ({ ...prev, is_active: e.target.checked }))}
                    className="w-4 h-4 rounded border-shade-40 text-ink focus:ring-ink cursor-pointer"
                  />
                  <span className="text-caption font-medium text-ink">Active workspace access</span>
                </label>
              )}

              <div className="flex flex-col-reverse sm:flex-row sm:justify-end gap-3 pt-3 border-t border-hairline-light">
                <button
                  type="button"
                  disabled={editSubmitting}
                  onClick={() => setEditModalOpen(false)}
                  className="min-h-[44px] px-xl py-2 rounded-full border border-hairline-light text-caption font-semibold text-ink hover:bg-canvas-cream cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={editSubmitting}
                  className="min-h-[44px] px-xl py-2 rounded-full bg-primary hover:bg-shade-70 text-on-primary text-caption font-semibold cursor-pointer disabled:opacity-50"
                >
                  {editSubmitting ? 'Saving...' : 'Save Changes'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Accessible Confirmation Modal (replaces window.confirm/alert) */}
      <ConfirmModal
        isOpen={confirmState.isOpen}
        title={confirmState.title}
        description={confirmState.description}
        confirmLabel={confirmState.confirmLabel}
        isLoading={confirmState.loading}
        variant="danger"
        onConfirm={handleConfirmAction}
        onCancel={closeConfirm}
      />
    </div>
  );
}

export default SettingsPage;
