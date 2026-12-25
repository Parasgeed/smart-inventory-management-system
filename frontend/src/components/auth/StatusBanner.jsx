// frontend/src/components/auth/StatusBanner.jsx

const VARIANT_STYLES = {
  error: {
    container: 'bg-red-50 border-red-200 text-red-800',
    iconColor: 'text-red-600',
    role: 'alert',
    icon: (
      <path
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth={2}
        d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"
      />
    ),
  },
  warning: {
    container: 'bg-amber-50 border-amber-200 text-amber-900',
    iconColor: 'text-amber-700',
    role: 'alert',
    icon: (
      <path
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth={2}
        d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"
      />
    ),
  },
  success: {
    container: 'bg-pistachio-10 border-green-300 text-ink',
    iconColor: 'text-green-800',
    role: 'status',
    icon: (
      <path
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth={2}
        d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"
      />
    ),
  },
  info: {
    container: 'bg-canvas-cream border-hairline-light text-ink',
    iconColor: 'text-shade-70',
    role: 'status',
    icon: (
      <path
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth={2}
        d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"
      />
    ),
  },
};

export default function StatusBanner({ id, variant = 'info', children, className = '' }) {
  if (!children) return null;
  const style = VARIANT_STYLES[variant] || VARIANT_STYLES.info;

  return (
    <div
      id={id}
      role={style.role}
      className={`flex items-start gap-2.5 p-3.5 rounded-md border text-caption leading-relaxed animate-fadeIn ${style.container} ${className}`}
    >
      <svg
        className={`w-4 h-4 mt-0.5 flex-shrink-0 ${style.iconColor}`}
        fill="none"
        stroke="currentColor"
        viewBox="0 0 24 24"
        aria-hidden="true"
      >
        {style.icon}
      </svg>
      <div className="flex-1 min-w-0">{children}</div>
    </div>
  );
}
