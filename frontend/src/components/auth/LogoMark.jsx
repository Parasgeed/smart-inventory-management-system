// frontend/src/components/auth/LogoMark.jsx

/**
 * Custom geometric brand mark for Smart Inventory.
 * Deliberately static (no pulse/bounce animation).
 */
export default function LogoMark({ variant = 'light', size = 'md' }) {
  const dimensions =
    size === 'sm' ? 'w-8 h-8' : size === 'lg' ? 'w-11 h-11' : 'w-9 h-9';
  const containerStyles =
    variant === 'dark'
      ? 'bg-canvas-light text-ink'
      : 'bg-primary text-on-primary';

  return (
    <div
      className={`${dimensions} ${containerStyles} rounded-lg flex items-center justify-center flex-shrink-0`}
      aria-hidden="true"
    >
      <svg
        viewBox="0 0 24 24"
        fill="none"
        className="w-5 h-5"
        xmlns="http://www.w3.org/2000/svg"
      >
        <path
          d="M12 2.75L20 7.25V16.75L12 21.25L4 16.75V7.25L12 2.75Z"
          stroke="currentColor"
          strokeWidth="1.75"
          strokeLinejoin="round"
        />
        <path
          d="M12 12L20 7.25M12 12L4 7.25M12 12V21.25"
          stroke="currentColor"
          strokeWidth="1.75"
          strokeLinejoin="round"
        />
        <circle cx="12" cy="12" r="1.5" fill="currentColor" />
      </svg>
    </div>
  );
}
