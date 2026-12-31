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
    <main className="space-y-7">
      <header>
        <h1 className="text-4xl font-semibold text-ink-900">Visão geral</h1>
        <p className="mt-1.5 text-[15px] text-ink-500">
          Postura de segurança do tenant nas últimas 24 horas.
        </p>
      </header>

      {forbidden && (
        <p role="alert" className="rounded-2xl bg-danger-50 px-5 py-4 text-[15px] text-danger-600">
          Nenhum módulo disponível para o seu perfil.
        </p>
      )}

      {!forbidden && loading && <p className="text-[15px] text-ink-500">Carregando resumo...</p>}

      {!forbidden && !loading && summary && (
        <div className="grid grid-cols-1 gap-5 md:grid-cols-3">
          <section className="rounded-2xl bg-surface p-5 shadow-card transition-shadow hover:shadow-card-hover">
            <h2 className="text-[13px] font-medium text-ink-500">Alertas (24h)</h2>
            <dl className="mt-4 space-y-3">
              {(Object.keys(summary.alerts) as Array<keyof AlertCounts>).map((status) => (
                <div key={status} className="flex items-center justify-between">
                  <span className="text-[14px] text-ink-600">{ALERT_STATUS_LABEL[status]}</span>
                  <dd className="text-[19px] font-semibold tabular-nums text-ink-900">
                    {summary.alerts[status]}
                  </dd>
                </div>
              ))}
            </dl>
          </section>

          <section className="rounded-2xl bg-surface p-5 shadow-card transition-shadow hover:shadow-card-hover">
            <h2 className="text-[13px] font-medium text-ink-500">Eventos SIEM (24h)</h2>
            <p className="mt-4 text-4xl font-semibold tabular-nums text-ink-900">
              {summary.siem_unavailable ? (
                <span className="text-base font-medium text-danger-600">Indisponível</span>
              ) : (
                summary.siem_event_count
              )}
            </p>
          </section>

          <section className="rounded-2xl bg-surface p-5 shadow-card transition-shadow hover:shadow-card-hover">
            <h2 className="text-[13px] font-medium text-ink-500">Notificações (24h)</h2>
            <dl className="mt-4 space-y-3">
              {(Object.keys(summary.notifications) as Array<keyof NotificationCounts>).map((status) => (
                <div key={status} className="flex items-center justify-between">
                  <span className="text-[14px] text-ink-600">{NOTIFICATION_STATUS_LABEL[status]}</span>
                  <dd className="text-[19px] font-semibold tabular-nums text-ink-900">
                    {summary.notifications[status]}
                  </dd>
                </div>
              ))}
            </dl>
          </section>
        </div>
      )}
    </main>
  );
}
