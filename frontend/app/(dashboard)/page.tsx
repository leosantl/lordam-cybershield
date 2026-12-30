"use client";
import { useEffect, useState } from "react";

type AlertCounts = { aberto: number; reconhecido: number; resolvido: number };
type NotificationCounts = { pendente: number; enviado: number; falhou: number; falhou_definitivo: number };
type DashboardSummary = {
  period_hours: number;
  alerts: AlertCounts;
  notifications: NotificationCounts;
  siem_event_count: number | null;
  siem_unavailable: boolean;
};

const ALERT_STATUS_LABEL: Record<keyof AlertCounts, string> = {
  aberto: "Abertos",
  reconhecido: "Reconhecidos",
  resolvido: "Resolvidos",
};

const NOTIFICATION_STATUS_LABEL: Record<keyof NotificationCounts, string> = {
  pendente: "Pendente",
  enviado: "Enviado",
  falhou: "Falhou",
  falhou_definitivo: "Falhou definitivo",
};

export default function DashboardPage() {
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [forbidden, setForbidden] = useState(false);

  useEffect(() => {
    async function load() {
      setLoading(true);
      setForbidden(false);
      try {
        const res = await fetch("/api/dashboard/summary");
        if (res.status === 403) {
          setForbidden(true);
          return;
        }
        if (res.ok) {
          setSummary(await res.json());
        }
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  return (
    <main className="space-y-6">
      <header>
        <h1 className="text-2xl font-semibold text-ink-900">Visão geral</h1>
        <p className="mt-1 text-sm text-ink-600">
          Postura de segurança do tenant nas últimas 24 horas.
        </p>
      </header>

      {forbidden && (
        <p role="alert" className="rounded-md border border-danger-100 bg-danger-50 px-4 py-3 text-sm text-danger-700">
          Nenhum módulo disponível para o seu perfil.
        </p>
      )}

      {!forbidden && loading && <p className="text-sm text-ink-500">Carregando resumo...</p>}

      {!forbidden && !loading && summary && (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <section className="rounded-lg border border-surface-border bg-surface p-4">
            <h2 className="text-sm font-medium uppercase tracking-wide text-ink-600">
              Alertas (24h)
            </h2>
            <dl className="mt-3 space-y-2">
              {(Object.keys(summary.alerts) as Array<keyof AlertCounts>).map((status) => (
                <div key={status} className="flex items-center justify-between">
                  <span className="text-sm text-ink-700">{ALERT_STATUS_LABEL[status]}</span>
                  <dd className="text-lg font-semibold text-ink-900">{summary.alerts[status]}</dd>
                </div>
              ))}
            </dl>
          </section>

          <section className="rounded-lg border border-surface-border bg-surface p-4">
            <h2 className="text-sm font-medium uppercase tracking-wide text-ink-600">
              Eventos SIEM (24h)
            </h2>
            <p className="mt-3 text-3xl font-semibold text-ink-900">
              {summary.siem_unavailable ? (
                <span className="text-base font-medium text-danger-700">Indisponível</span>
              ) : (
                summary.siem_event_count
              )}
            </p>
          </section>

          <section className="rounded-lg border border-surface-border bg-surface p-4">
            <h2 className="text-sm font-medium uppercase tracking-wide text-ink-600">
              Notificações (24h)
            </h2>
            <dl className="mt-3 space-y-2">
              {(Object.keys(summary.notifications) as Array<keyof NotificationCounts>).map((status) => (
                <div key={status} className="flex items-center justify-between">
                  <span className="text-sm text-ink-700">{NOTIFICATION_STATUS_LABEL[status]}</span>
                  <dd className="text-lg font-semibold text-ink-900">{summary.notifications[status]}</dd>
                </div>
              ))}
            </dl>
          </section>
        </div>
      )}
    </main>
  );
}
