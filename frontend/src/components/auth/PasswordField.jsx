// frontend/src/components/auth/PasswordField.jsx
import { useState } from 'react';

export default function PasswordField({
  id,
  name,
  label = 'Password',
  labelRight,
  value,
  onChange,
  placeholder = '••••••••••',
  autoComplete = 'current-password',
  error,
  required = false,
  disabled = false,
  helperText,
  describedByIds = [],
}) {
  const [visible, setVisible] = useState(false);

  const errorId = `${id}-error`;
  const helperId = `${id}-helper`;
  const ariaDescribedBy = [
    ...describedByIds,
    helperText ? helperId : null,
    error ? errorId : null,
  ]
    .filter(Boolean)
    .join(' ');

  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between gap-2">
        <label htmlFor={id} className="block text-caption font-semibold text-ink">
          {label}
          {required && <span className="sr-only"> (required)</span>}
        </label>
        {labelRight}
      </div>

      <div className="relative">
        <input
          id={id}
          name={name || id}
          type={visible ? 'text' : 'password'}
          autoComplete={autoComplete}
          required={required}
          disabled={disabled}
          value={value}
          onChange={onChange}
          placeholder={placeholder}
          aria-invalid={Boolean(error)}
          aria-describedby={ariaDescribedBy || undefined}
          className={`block w-full min-h-[44px] pl-3.5 pr-11 py-2.5 bg-canvas-light border rounded-md text-body-md text-ink placeholder-shade-50 focus:outline-none focus:ring-2 transition-colors disabled:bg-shade-10 disabled:cursor-not-allowed ${
            error
              ? 'border-red-500 focus:ring-red-500 focus:border-red-500'
              : 'border-hairline-light hover:border-shade-30 focus:ring-ink focus:border-ink'
          }`}
        />
        <button
          type="button"
          onClick={() => setVisible((prev) => !prev)}
          aria-label={visible ? 'Hide password' : 'Show password'}
          aria-pressed={visible}
          disabled={disabled}
          className="absolute inset-y-0 right-0 flex items-center justify-center w-11 text-shade-60 hover:text-ink focus:outline-none focus:ring-2 focus:ring-inset focus:ring-ink rounded-r-md transition-colors cursor-pointer disabled:opacity-50"
        >
          {visible ? (
            <svg className="w-[18px] h-[18px]" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={1.8}
                d="M13.875 18.825A10.05 10.05 0 0112 19c-4.478 0-8.268-2.943-9.543-7a9.97 9.97 0 011.563-3.029m5.858.908a3 3 0 114.243 4.243M9.878 9.878l4.242 4.242M9.88 9.88l-3.29-3.29m7.532 7.532l3.29 3.29M3 3l3.59 3.59m0 0A9.953 9.953 0 0112 5c4.478 0 8.268 2.943 9.543 7a10.025 10.025 0 01-4.132 5.411m0 0L21 21"
              />
            </svg>
          ) : (
            <svg className="w-[18px] h-[18px]" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={1.8}
                d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"
              />
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={1.8}
                d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z"
              />
            </svg>
          )}
        </button>
      </div>

      {helperText && !error && (
        <p id={helperId} className="text-micro text-shade-60">
          {helperText}
        </p>
      )}
      {error && (
        <p id={errorId} role="alert" className="text-micro text-red-700 font-medium">
          {error}
        </p>
      )}
    </div>
  );
}
