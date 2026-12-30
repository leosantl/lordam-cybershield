"use client";
import { useState } from "react";

type SiemEvent = {
  id: string;
  source: string;
  event_type: string;
  created_at: string;
  detail: Record<string, unknown> | null;
};

type SiemEventsResponse = {
  items: SiemEvent[];
  total: number;
};

// Mesmo page size usado nos controles de paginacao abaixo (limit/offset) --
// bem abaixo do teto de 200 aceito por GET /v1/siem/events.
const PAGE_SIZE = 20;

const SOURCE_LABEL: Record<string, string> = {
  security: "Segurança",
  audit: "Auditoria",
};

function formatSource(source: string) {
  return SOURCE_LABEL[source] ?? source;
}

function sourceBadgeClass(source: string) {
  return source === "security"
    ? "bg-danger-50 text-danger-700"
    : "bg-accent-50 text-accent-700";
}

export default function SiemPage() {
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [eventType, setEventType] = useState("");
  const [q, setQ] = useState("");

  const [events, setEvents] = useState<SiemEvent[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [hasSearched, setHasSearched] = useState(false);

  async function runSearch(nextOffset: number) {
    setError(null);
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (dateFrom) params.set("from", dateFrom);
      if (dateTo) params.set("to", dateTo);
      if (eventType) params.set("event_type", eventType);
      if (q) params.set("q", q);
      params.set("limit", String(PAGE_SIZE));
      params.set("offset", String(nextOffset));

      const res = await fetch(`/api/siem/events?${params.toString()}`);

      if (res.status === 503) {
        setError(
          "Busca indisponível no momento: o serviço de busca (OpenSearch) está fora do ar. Tente novamente em instantes."
        );
        setEvents([]);
        setTotal(0);
        return;
      }
      if (!res.ok) {
        setError("Não foi possível carregar os eventos. Tente novamente.");
        setEvents([]);
        setTotal(0);
        return;
      }

      const body: SiemEventsResponse = await res.json();
      setEvents(body.items ?? []);
      setTotal(body.total ?? 0);
      setOffset(nextOffset);
    } finally {
      setLoading(false);
      setHasSearched(true);
    }
  }

  function handleSearch(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    runSearch(0);
  }

  const canGoPrev = offset > 0 && !loading;
  const canGoNext = offset + PAGE_SIZE < total && !loading;
  const rangeStart = total === 0 ? 0 : offset + 1;
  const rangeEnd = Math.min(offset + PAGE_SIZE, total);

  return (
    <main className="space-y-6">
      <header>
        <h1 className="text-2xl font-semibold text-ink-900">SIEM</h1>
        <p className="mt-1 text-sm text-ink-600">
          Busca de eventos de auditoria e segurança do tenant.
        </p>
      </header>

      <form
        className="flex flex-wrap items-end gap-4 rounded-lg border border-surface-border bg-surface p-4"
        onSubmit={handleSearch}
      >
        <div>
          <label htmlFor="dateFrom" className="block text-sm font-medium text-ink-700">
            Data inicial
          </label>
          <input
            id="dateFrom"
            type="date"
            className="mt-1 rounded-md border border-surface-border bg-surface px-3 py-2 text-sm text-ink-900 focus:border-accent-500 focus:outline-none focus:ring-2 focus:ring-accent-500/40"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
          />
        </div>
        <div>
          <label htmlFor="dateTo" className="block text-sm font-medium text-ink-700">
            Data final
          </label>
          <input
            id="dateTo"
            type="date"
            className="mt-1 rounded-md border border-surface-border bg-surface px-3 py-2 text-sm text-ink-900 focus:border-accent-500 focus:outline-none focus:ring-2 focus:ring-accent-500/40"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
          />
        </div>
        <div>
          <label htmlFor="eventType" className="block text-sm font-medium text-ink-700">
            Tipo de evento
          </label>
          <input
            id="eventType"
            className="mt-1 rounded-md border border-surface-border bg-surface px-3 py-2 text-sm text-ink-900 focus:border-accent-500 focus:outline-none focus:ring-2 focus:ring-accent-500/40"
            value={eventType}
            onChange={(e) => setEventType(e.target.value)}
            placeholder="auth.login_failed"
          />
        </div>
        <div className="min-w-[14rem] flex-1">
          <label htmlFor="q" className="block text-sm font-medium text-ink-700">
            Busca livre
          </label>
          <input
            id="q"
            className="mt-1 w-full rounded-md border border-surface-border bg-surface px-3 py-2 text-sm text-ink-900 focus:border-accent-500 focus:outline-none focus:ring-2 focus:ring-accent-500/40"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
        </div>
        <button
          type="submit"
          disabled={loading}
          className="rounded-md bg-accent-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-accent-700 focus:outline-none focus:ring-2 focus:ring-accent-500/40 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {loading ? "Buscando..." : "Buscar"}
        </button>
      </form>

      {error && (
        <p
          role="alert"
          className="rounded-md border border-danger-100 bg-danger-50 px-4 py-3 text-sm text-danger-700"
        >
          {error}
        </p>
      )}

      {!error && (
        <div className="overflow-hidden rounded-lg border border-surface-border bg-surface">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-surface-border bg-surface-muted text-xs uppercase tracking-wide text-ink-600">
                <th className="px-4 py-3 font-medium">Data</th>
                <th className="px-4 py-3 font-medium">Origem</th>
                <th className="px-4 py-3 font-medium">Tipo</th>
                <th className="px-4 py-3 font-medium">Detalhe</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-surface-border">
              {loading && (
                <tr>
                  <td colSpan={4} className="px-4 py-6 text-center text-sm text-ink-500">
                    Buscando eventos...
                  </td>
                </tr>
              )}

              {!loading && hasSearched && events.length === 0 && (
                <tr>
                  <td colSpan={4} className="px-4 py-6 text-center text-sm text-ink-500">
                    Nenhum evento encontrado para os filtros informados.
                  </td>
                </tr>
              )}

              {!loading && !hasSearched && (
                <tr>
                  <td colSpan={4} className="px-4 py-6 text-center text-sm text-ink-500">
                    Use os filtros acima e clique em "Buscar" para consultar eventos.
                  </td>
                </tr>
              )}

              {!loading &&
                events.map((event) => (
                  <tr key={event.id} className="hover:bg-surface-muted/60">
                    <td className="whitespace-nowrap px-4 py-3 text-ink-700">
                      {new Date(event.created_at).toLocaleString("pt-BR")}
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`inline-flex rounded-full px-2 py-0.5 text-xs font-medium ${sourceBadgeClass(
                          event.source
                        )}`}
                      >
                        {formatSource(event.source)}
                      </span>
                    </td>
                    <td className="px-4 py-3 font-medium text-ink-900">{event.event_type}</td>
                    <td className="px-4 py-3 text-ink-600">
                      {event.detail ? (
                        <details>
                          <summary className="cursor-pointer text-accent-600 hover:text-accent-700">
                            ver detalhe
                          </summary>
                          <pre className="mt-1 max-w-xs overflow-x-auto whitespace-pre-wrap text-xs text-ink-600">
                            {JSON.stringify(event.detail, null, 2)}
                          </pre>
                        </details>
                      ) : (
                        <span className="text-ink-400">—</span>
                      )}
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>

          {hasSearched && total > 0 && (
            <div className="flex items-center justify-between border-t border-surface-border bg-surface-muted px-4 py-3 text-sm text-ink-600">
              <p>
                Mostrando {rangeStart}–{rangeEnd} de {total}
              </p>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => runSearch(Math.max(0, offset - PAGE_SIZE))}
                  disabled={!canGoPrev}
                  className="rounded-md border border-surface-border bg-surface px-3 py-1.5 text-sm font-medium text-ink-700 transition-colors hover:bg-surface-muted disabled:cursor-not-allowed disabled:opacity-50"
                >
                  Anterior
                </button>
                <button
                  type="button"
                  onClick={() => runSearch(offset + PAGE_SIZE)}
                  disabled={!canGoNext}
                  className="rounded-md border border-surface-border bg-surface px-3 py-1.5 text-sm font-medium text-ink-700 transition-colors hover:bg-surface-muted disabled:cursor-not-allowed disabled:opacity-50"
                >
                  Próxima
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </main>
  );
}
