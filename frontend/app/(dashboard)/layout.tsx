export default function DashboardLayout({
  children,
  role,
}: {
  children: React.ReactNode;
  // Opcional: o App Router do Next.js não injeta props arbitrárias em
  // layout.tsx (apenas children/params), então nenhum valor "role" chega
  // aqui automaticamente hoje. Mantido opcional para satisfazer o
  // contrato LayoutProps do Next 16 e, na ausência de valor, assume o
  // papel menos privilegiado (oculta itens de administrador/analista).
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

          <a
            href="/audit"
            className="block rounded-md px-3 py-2 text-sm font-medium text-ink-700 transition-colors hover:bg-surface-muted hover:text-ink-900 focus:outline-none focus:ring-2 focus:ring-accent-500/40"
          >
            Auditoria
          </a>

          {(role === "administrador" || role === "analista") && (
            <a
              href="/health"
              className="block rounded-md px-3 py-2 text-sm font-medium text-ink-700 transition-colors hover:bg-surface-muted hover:text-ink-900 focus:outline-none focus:ring-2 focus:ring-accent-500/40"
            >
              Saude dos agentes
            </a>
          )}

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

          {role === "administrador" && (
            <a
              href="/users"
              className="block rounded-md px-3 py-2 text-sm font-medium text-ink-700 transition-colors hover:bg-surface-muted hover:text-ink-900 focus:outline-none focus:ring-2 focus:ring-accent-500/40"
            >
              Gerenciar usuarios
            </a>
          )}
        </div>
      </nav>

      <main className="flex-1 p-8">{children}</main>
    </div>
  );
}
