// frontend/src/components/auth/DevLinkCard.jsx
import { useState } from 'react';

/**
 * Displays a development-only verification/reset/invite link returned by the backend
 * when SMTP is not configured in non-production environments.
 */
export default function DevLinkCard({ url, label = 'Development link' }) {
  const [copied, setCopied] = useState(false);

  const isSafeUrl =
    typeof url === 'string' &&
    ((url.startsWith('/') && !url.startsWith('//')) || /^https?:\/\//i.test(url));

  if (!isSafeUrl) return null;

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Fallback for restricted clipboard contexts
      setCopied(false);
    }
  };

  return (
    <div className="p-3.5 rounded-md bg-canvas-cream border border-dashed border-shade-40 text-left space-y-2">
      <div className="flex items-center justify-between gap-2">
        <span className="text-eyebrow-cap font-semibold uppercase tracking-wider text-shade-60">
          {label} (non-production)
        </span>
        <button
          type="button"
          onClick={handleCopy}
          className="px-2.5 py-1 text-micro font-semibold rounded-full border border-ink bg-canvas-light text-ink hover:bg-shade-10 transition-colors cursor-pointer"
        >
          {copied ? 'Copied' : 'Copy link'}
        </button>
      </div>
      <p className="text-micro font-mono text-shade-70 break-all bg-canvas-light p-2 rounded border border-hairline-light">
        {url}
      </p>
      <a
        href={url}
        className="inline-flex items-center gap-1 text-caption font-semibold text-ink underline underline-offset-2 hover:text-shade-70"
      >
        <span>Open link</span>
        <span aria-hidden="true">→</span>
      </a>
    </div>
  );
}
