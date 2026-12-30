// frontend/app/(dashboard)/DashboardNav.tsx — componente puro e testavel
// que so recebe `role` (nunca le cookie/sessao sozinho). Extraido de
// layout.tsx porque o App Router do Next.js so injeta children/params em
// layout.tsx, nunca props arbitrarias como "role" -- quem resolve o papel
// a partir da sessao agora e layout.tsx (server component, via
// lib/session.ts), que repassa aqui como prop normal.
export default function DashboardNav({
  children,
  role,
}: {
  children: React.ReactNode;
  role?: string;
}) {
  return (
    <div className="flex min-h-screen bg-surface-subtle">
      <nav
        aria-label="Navegação principal"
        className="w-56 shrink-0 space-y-6 border-r border-surface-border bg-surface p-4"
      >
        <p className="text-sm font-medium uppercase tracking-wide text-accent-600">
          LORDAM
        </p>

        <div className="space-y-1">
          <a
            href="/"
            className="block rounded-md px-3 py-2 text-sm font-medium text-ink-700 transition-colors hover:bg-surface-muted hover:text-ink-900 focus:outline-none focus:ring-2 focus:ring-accent-500/40"
          >
            Visão geral
          </a>

          {(role === "administrador" || role === "analista") && (
            <a
              href="/siem"
              className="block rounded-md px-3 py-2 text-sm font-medium text-ink-700 transition-colors hover:bg-surface-muted hover:text-ink-900 focus:outline-none focus:ring-2 focus:ring-accent-500/40"
            >
              SIEM
            </a>
          )}

          {(role === "administrador" || role === "analista") && (
            <a
              href="/alertas"
              className="block rounded-md px-3 py-2 text-sm font-medium text-ink-700 transition-colors hover:bg-surface-muted hover:text-ink-900 focus:outline-none focus:ring-2 focus:ring-accent-500/40"
            >
              Alertas
            </a>
          )}
        </div>
      </nav>

      <main className="flex-1 p-8">{children}</main>
    </div>
  );
}
