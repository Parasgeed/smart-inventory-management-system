// frontend/src/components/auth/AuthShell.jsx
import { Link } from 'react-router-dom';
import LogoMark from './LogoMark';

const TRUST_HIGHLIGHTS = [
  {
    title: 'Multi-tenant workspace isolation',
    description: 'Every organization operates in a strictly scoped, encrypted inventory environment.',
  },
  {
    title: 'Audit-trailed stock movements',
    description: 'Full history across sales, purchases, returns, and adjustments with zero silent drift.',
  },
  {
    title: 'Role-based team access',
    description: 'Invite owners, admins, managers, and staff with granular permissions and session control.',
  },
];

export default function AuthShell({ children, title, subtitle, footer }) {
  return (
    <div className="min-h-screen w-full flex flex-col lg:flex-row bg-canvas-cream font-sans text-ink">
      {/* Left Brand & Trust Panel (Desktop) */}
      <aside className="hidden lg:flex lg:w-[46%] xl:w-[44%] bg-canvas-night text-on-primary flex-col justify-between p-12 xl:p-16 border-r border-hairline-dark">
        <div>
          <Link
            to="/login"
            className="inline-flex items-center gap-3 focus:outline-none focus:ring-2 focus:ring-on-primary focus:ring-offset-4 focus:ring-offset-canvas-night rounded-md"
          >
            <LogoMark variant="dark" size="md" />
            <span className="font-display text-heading-md font-medium tracking-tight text-on-primary">
              Smart Inventory
            </span>
          </Link>
        </div>

        <div className="my-12 max-w-md space-y-10">
          <div className="space-y-4">
            <p className="text-eyebrow-cap uppercase tracking-[0.14em] text-link-mint font-medium">
              Inventory Operations Platform
            </p>
            <h2 className="font-display text-display-md font-light leading-[1.12] tracking-tight text-on-primary">
              Precision control for every SKU, order, and team.
            </h2>
            <p className="text-body-md text-link-cool-3 leading-relaxed">
              Manage purchasing, fulfillment, invoicing, and stock accuracy from one calm, dependable workspace.
            </p>
          </div>

          <ul className="space-y-5 pt-8 border-t border-hairline-dark">
            {TRUST_HIGHLIGHTS.map((item) => (
              <li key={item.title} className="flex items-start gap-3.5">
                <span
                  className="mt-0.5 w-5 h-5 rounded-full bg-surface-elevated-dark border border-link-mint/30 flex items-center justify-center flex-shrink-0"
                  aria-hidden="true"
                >
                  <svg className="w-3 h-3 text-aloe-10" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M5 13l4 4L19 7" />
                  </svg>
                </span>
                <div>
                  <p className="text-caption font-semibold text-on-primary leading-snug">
                    {item.title}
                  </p>
                  <p className="text-micro text-link-cool-2 mt-0.5 leading-relaxed">
                    {item.description}
                  </p>
                </div>
              </li>
            ))}
          </ul>
        </div>

        <div className="flex items-center justify-between text-micro text-link-cool-2 pt-6 border-t border-hairline-dark">
          <span>© 2026 SimSys Inc.</span>
          <span className="text-link-cool-1">Enterprise SaaS Edition</span>
        </div>
      </aside>

      {/* Right Form Panel */}
      <main className="flex-1 flex flex-col justify-between min-h-screen px-6 py-8 sm:px-10 lg:px-16">
        {/* Compact Mobile Brand Header */}
        <div className="lg:hidden flex items-center justify-center mb-8">
          <Link to="/login" className="inline-flex items-center gap-2.5">
            <LogoMark variant="light" size="sm" />
            <span className="font-display text-heading-md font-medium tracking-tight text-ink">
              Smart Inventory
            </span>
          </Link>
        </div>

        {/* Centered Form Card */}
        <div className="flex-1 flex items-center justify-center">
          <div className="w-full max-w-[440px]">
            <div className="bg-canvas-light rounded-xl border border-hairline-light p-7 sm:p-9 shadow-[0_8px_8px_rgba(0,0,0,0.04),_0_4px_4px_rgba(0,0,0,0.03),_0_2px_2px_rgba(0,0,0,0.03),_0_0_0_1px_rgba(0,0,0,0.04)] animate-fadeIn">
              {(title || subtitle) && (
                <div className="mb-6">
                  {title && (
                    <h1 className="font-display text-heading-xl font-medium tracking-tight text-ink">
                      {title}
                    </h1>
                  )}
                  {subtitle && (
                    <p className="mt-1.5 text-body-md text-shade-60 leading-relaxed">
                      {subtitle}
                    </p>
                  )}
                </div>
              )}

              {children}
            </div>

            {footer && <div className="mt-6 text-center">{footer}</div>}
          </div>
        </div>

        {/* Legal / Support Footer */}
        <footer className="mt-8 pt-4 text-center flex flex-wrap items-center justify-center gap-x-5 gap-y-2 text-micro text-shade-60">
          <span className="lg:hidden">© 2026 SimSys Inc.</span>
          <a
            href="#terms"
            onClick={(e) => e.preventDefault()}
            className="hover:text-ink transition-colors underline-offset-2 hover:underline"
          >
            Terms
          </a>
          <a
            href="#privacy"
            onClick={(e) => e.preventDefault()}
            className="hover:text-ink transition-colors underline-offset-2 hover:underline"
          >
            Privacy
          </a>
          <a
            href="mailto:support@simsys.local"
            className="hover:text-ink transition-colors underline-offset-2 hover:underline"
          >
            Support
          </a>
        </footer>
      </main>
    </div>
  );
}
