// frontend/app/(dashboard)/DashboardNav.tsx — componente puro e testavel
// que so recebe `role` (nunca le cookie/sessao sozinho). Extraido de
// layout.tsx porque o App Router do Next.js so injeta children/params em
// layout.tsx, nunca props arbitrarias como "role" -- quem resolve o papel
// a partir da sessao agora e layout.tsx (server component, via
// lib/session.ts), que repassa aqui como prop normal.
import SessionControls from "./SessionControls";

export default function DashboardNav({
  children,
  role,
  expiresAt,
}: {
  children: React.ReactNode;
  role?: string;
  expiresAt?: number;
}) {
  return (
    <div className="flex min-h-screen bg-surface-subtle">
      <nav
        aria-label="Navegação principal"
        className="sticky top-0 h-screen w-60 shrink-0 space-y-6 border-r border-black/5 bg-surface/70 p-5 backdrop-blur-xl"
      >
        <div className="flex items-center gap-2 px-1">
          <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-ink-900">
            <svg viewBox="0 0 24 24" fill="none" className="h-4 w-4 text-white" aria-hidden="true">
              <path
                d="M12 2.5 4 6v5.5c0 5.2 3.4 9.4 8 10.5 4.6-1.1 8-5.3 8-10.5V6l-8-3.5Z"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinejoin="round"
              />
            </svg>
          </div>
          <p className="text-[13px] font-semibold text-ink-900">LORDAM</p>
        </div>

        <div className="space-y-0.5">
          <a
            href="/"
            className="flex items-center rounded-[0.6rem] px-3 py-2 text-[14px] font-medium text-ink-700 transition-colors hover:bg-ink-900/5 hover:text-ink-900 focus:outline-none focus:ring-2 focus:ring-accent-500/40"
          >
            Visão geral
          </a>

          {(role === "administrador" || role === "analista") && (
            <a
              href="/siem"
              className="flex items-center rounded-[0.6rem] px-3 py-2 text-[14px] font-medium text-ink-700 transition-colors hover:bg-ink-900/5 hover:text-ink-900 focus:outline-none focus:ring-2 focus:ring-accent-500/40"
            >
              SIEM
            </a>
          )}

          {(role === "administrador" || role === "analista") && (
            <a
              href="/alertas"
              className="flex items-center rounded-[0.6rem] px-3 py-2 text-[14px] font-medium text-ink-700 transition-colors hover:bg-ink-900/5 hover:text-ink-900 focus:outline-none focus:ring-2 focus:ring-accent-500/40"
            >
              Alertas
            </a>
          )}

          {role === "administrador" && (
            <a
              href="/usuarios"
              className="flex items-center rounded-[0.6rem] px-3 py-2 text-[14px] font-medium text-ink-700 transition-colors hover:bg-ink-900/5 hover:text-ink-900 focus:outline-none focus:ring-2 focus:ring-accent-500/40"
            >
              Usuários
            </a>
          )}

          {role === "administrador" && (
            <a
              href="/chaves-api"
              className="flex items-center rounded-[0.6rem] px-3 py-2 text-[14px] font-medium text-ink-700 transition-colors hover:bg-ink-900/5 hover:text-ink-900 focus:outline-none focus:ring-2 focus:ring-accent-500/40"
            >
              Chaves de API
            </a>
          )}
        </div>

        <SessionControls expiresAt={expiresAt} />
      </nav>

      <main className="flex-1 px-10 py-9">{children}</main>
    </div>
  );
}
