// frontend/src/components/auth/PasswordStrength.jsx
import { validatePasswordRules } from '../../utils/auth';

export default function PasswordStrength({ id, password }) {
  const rules = validatePasswordRules(password);

  const items = [
    { key: 'minLength', label: '10+ characters', met: rules.minLength },
    { key: 'hasUpper', label: '1 uppercase letter', met: rules.hasUpper },
    { key: 'hasLower', label: '1 lowercase letter', met: rules.hasLower },
    { key: 'hasDigit', label: '1 number', met: rules.hasDigit },
  ];

  const metCount = items.filter((item) => item.met).length;

  return (
    <div id={id} className="mt-2 p-3 rounded-md bg-canvas-cream border border-hairline-light space-y-2" aria-live="polite">
      <div className="flex items-center justify-between text-micro">
        <span className="font-medium text-shade-60">Password requirements</span>
        <span className={rules.valid ? 'text-green-800 font-semibold' : 'text-shade-60'}>
          {metCount}/4 met
        </span>
      </div>

      {/* Subtle strength bar */}
      <div className="grid grid-cols-4 gap-1" aria-hidden="true">
        {[1, 2, 3, 4].map((step) => (
          <span
            key={step}
            className={`h-1 rounded-full transition-colors ${
              step <= metCount
                ? metCount === 4 && rules.maxBytes
                  ? 'bg-green-700'
                  : 'bg-shade-70'
                : 'bg-shade-30'
            }`}
          />
        ))}
      </div>

      <ul className="grid grid-cols-1 sm:grid-cols-2 gap-x-3 gap-y-1 text-micro">
        {items.map((item) => (
          <li
            key={item.key}
            className={`flex items-center gap-1.5 ${
              item.met ? 'text-green-800 font-medium' : 'text-shade-60'
            }`}
          >
            {item.met ? (
              <svg className="w-3.5 h-3.5 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M5 13l4 4L19 7" />
              </svg>
            ) : (
              <svg className="w-3.5 h-3.5 flex-shrink-0 text-shade-50" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
                <circle cx="12" cy="12" r="8" strokeWidth={1.8} />
              </svg>
            )}
            <span>
              {item.label}
              <span className="sr-only">{item.met ? ' (met)' : ' (not met)'}</span>
            </span>
          </li>
        ))}
      </ul>

      {!rules.maxBytes && (
        <p role="alert" className="text-micro text-red-700 font-medium pt-1">
          Password exceeds maximum length of 72 UTF-8 bytes ({rules.byteLength}/72).
        </p>
      )}
    </div>
  );
}
