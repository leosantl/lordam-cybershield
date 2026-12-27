export default function Home() {
  return (
    <main className="mx-auto flex min-h-screen max-w-5xl flex-col px-6 py-10">
      <header className="border-b border-surface-border pb-6">
        <p className="text-sm font-medium uppercase tracking-wide text-accent-600">
          LORDAM
        </p>
        <h1 className="mt-1 text-2xl font-semibold text-ink-900">
          CyberShield
        </h1>
        <p className="mt-2 max-w-2xl text-sm text-ink-600">
          Plataforma de gestão de segurança cibernética. O painel operacional
          será exibido aqui após a configuração inicial.
        </p>
      </header>

      <section className="mt-6 rounded-md border border-surface-border bg-surface px-6 py-8">
        <h2 className="text-base font-medium text-ink-900">
          Ambiente em configuração
        </h2>
        <p className="mt-2 text-sm text-ink-600">
          Nenhum módulo está disponível no momento. Os recursos de
          monitoramento e gestão de incidentes serão habilitados conforme o
          projeto avança.
        </p>
      </section>
    </main>
  );
}
