"use client";
import { useEffect, useState } from "react";

type AlertItem = {
  id: string;
  rule_name: string;
  status: string;
  event_count: number;
  window_minutes: number;
  first_seen: string;
  last_seen: string;
  resolved_at: string | null;
  last_notification_status: string | null;
};

type AlertsResponse = {
  items: AlertItem[];
  total: number;
};

const STATUS_LABEL: Record<string, string> = {
  aberto: "Aberto",
  reconhecido: "Reconhecido",
  resolvido: "Resolvido",
};

function statusBadgeClass(status: string) {
  if (status === "aberto") return "bg-danger-50 text-danger-700";
  if (status === "reconhecido") return "bg-accent-50 text-accent-700";
  return "bg-surface-muted text-ink-600";
}

const NOTIFICATION_STATUS_LABEL: Record<string, string> = {
  pendente: "Pendente",
  enviado: "Enviado",
  falhou: "Falhou",
  falhou_definitivo: "Falhou definitivo",
};

function notificationBadgeClass(status: string) {
  if (status === "enviado") return "bg-accent-50 text-accent-700";
  if (status === "falhou" || status === "falhou_definitivo") return "bg-danger-50 text-danger-700";
  return "bg-surface-muted text-ink-600";
}

export default function AlertasPage() {
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [updatingId, setUpdatingId] = useState<string | null>(null);

  async function loadAlerts() {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch("/api/alerts");
      if (!res.ok) {
        setError("Não foi possível carregar os alertas. Tente novamente.");
        setAlerts([]);
        return;
      }
      const body: AlertsResponse = await res.json();
      setAlerts(body.items ?? []);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadAlerts();
  }, []);

  async function updateStatus(id: string, status: "reconhecido" | "resolvido") {
    setUpdatingId(id);
    try {
      const res = await fetch(`/api/alerts/${id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status }),
      });
      if (!res.ok) {
        setError("Não foi possível atualizar o alerta. Tente novamente.");
        return;
      }
      await loadAlerts();
    } finally {
      setUpdatingId(null);
    }
  }

  return (
    <main className="space-y-6">
      <header>
        <h1 className="text-2xl font-semibold text-ink-900">Alertas</h1>
        <p className="mt-1 text-sm text-ink-600">
          Alertas gerados pelas regras de detecção sobre os eventos de segurança do tenant.
        </p>
      </header>

      {error && (
        <p role="alert" className="rounded-md border border-danger-100 bg-danger-50 px-4 py-3 text-sm text-danger-700">
          {error}
        </p>
      )}

      {!error && (
        <div className="overflow-hidden rounded-lg border border-surface-border bg-surface">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-surface-border bg-surface-muted text-xs uppercase tracking-wide text-ink-600">
                <th className="px-4 py-3 font-medium">Regra</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Eventos</th>
                <th className="px-4 py-3 font-medium">Última ocorrência</th>
                <th className="px-4 py-3 font-medium">Notificação</th>
                <th className="px-4 py-3 font-medium">Ações</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-surface-border">
              {loading && (
                <tr>
                  <td colSpan={6} className="px-4 py-6 text-center text-sm text-ink-500">
                    Carregando alertas...
                  </td>
                </tr>
              )}

              {!loading && alerts.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-4 py-6 text-center text-sm text-ink-500">
                    Nenhum alerta no momento.
                  </td>
                </tr>
              )}

              {!loading &&
                alerts.map((alert) => (
                  <tr key={alert.id} className="hover:bg-surface-muted/60">
                    <td className="px-4 py-3 font-medium text-ink-900">{alert.rule_name}</td>
                    <td className="px-4 py-3">
                      <span className={`inline-flex rounded-full px-2 py-0.5 text-xs font-medium ${statusBadgeClass(alert.status)}`}>
                        {STATUS_LABEL[alert.status] ?? alert.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-ink-700">{alert.event_count}</td>
                    <td className="px-4 py-3 text-ink-700">
                      {new Date(alert.last_seen).toLocaleString("pt-BR")}
                    </td>
                    <td className="px-4 py-3">
                      {alert.last_notification_status && (
                        <span className={`inline-flex rounded-full px-2 py-0.5 text-xs font-medium ${notificationBadgeClass(alert.last_notification_status)}`}>
                          {NOTIFICATION_STATUS_LABEL[alert.last_notification_status] ?? alert.last_notification_status}
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      {alert.status !== "resolvido" && (
                        <div className="flex gap-2">
                          {alert.status === "aberto" && (
                            <button
                              type="button"
                              disabled={updatingId === alert.id}
                              onClick={() => updateStatus(alert.id, "reconhecido")}
                              className="rounded-md border border-surface-border bg-surface px-3 py-1.5 text-sm font-medium text-ink-700 transition-colors hover:bg-surface-muted disabled:cursor-not-allowed disabled:opacity-50"
                            >
                              Reconhecer
                            </button>
                          )}
                          <button
                            type="button"
                            disabled={updatingId === alert.id}
                            onClick={() => updateStatus(alert.id, "resolvido")}
                            className="rounded-md bg-accent-600 px-3 py-1.5 text-sm font-medium text-white transition-colors hover:bg-accent-700 disabled:cursor-not-allowed disabled:opacity-60"
                          >
                            Resolver
                          </button>
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      )}
    </main>
  );
}
