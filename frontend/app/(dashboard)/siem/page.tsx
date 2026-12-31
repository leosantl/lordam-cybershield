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
    ? "bg-danger-50 text-danger-600"
    : "bg-accent-50 text-accent-600";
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
        <h1 className="text-4xl font-semibold text-ink-900">SIEM</h1>
        <p className="mt-1.5 text-[15px] text-ink-500">
          Busca de eventos de auditoria e segurança do tenant.
        </p>
      </header>

      <form
        className="flex flex-wrap items-end gap-4 rounded-2xl bg-surface p-5 shadow-card"
        onSubmit={handleSearch}
      >
        <div>
          <label htmlFor="dateFrom" className="mb-1.5 block text-[13px] font-medium text-ink-600">
            Data inicial
          </label>
          <input
            id="dateFrom"
            type="date"
            className="rounded-xl border border-transparent bg-surface-muted px-3.5 py-2 text-[14px] text-ink-900 transition-shadow focus:border-accent-500 focus:bg-surface focus:outline-none focus:ring-4 focus:ring-accent-500/15"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
          />
        </div>
        <div>
          <label htmlFor="dateTo" className="mb-1.5 block text-[13px] font-medium text-ink-600">
            Data final
          </label>
          <input
            id="dateTo"
            type="date"
            className="rounded-xl border border-transparent bg-surface-muted px-3.5 py-2 text-[14px] text-ink-900 transition-shadow focus:border-accent-500 focus:bg-surface focus:outline-none focus:ring-4 focus:ring-accent-500/15"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
          />
        </div>
        <div>
          <label htmlFor="eventType" className="mb-1.5 block text-[13px] font-medium text-ink-600">
            Tipo de evento
          </label>
          <input
            id="eventType"
            className="rounded-xl border border-transparent bg-surface-muted px-3.5 py-2 text-[14px] text-ink-900 transition-shadow placeholder:text-ink-400 focus:border-accent-500 focus:bg-surface focus:outline-none focus:ring-4 focus:ring-accent-500/15"
            value={eventType}
            onChange={(e) => setEventType(e.target.value)}
            placeholder="auth.login_failed"
          />
        </div>
        <div className="min-w-[14rem] flex-1">
          <label htmlFor="q" className="mb-1.5 block text-[13px] font-medium text-ink-600">
            Busca livre
          </label>
          <input
            id="q"
            className="w-full rounded-xl border border-transparent bg-surface-muted px-3.5 py-2 text-[14px] text-ink-900 transition-shadow focus:border-accent-500 focus:bg-surface focus:outline-none focus:ring-4 focus:ring-accent-500/15"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
        </div>
        <button
          type="submit"
          disabled={loading}
          className="rounded-full bg-accent-500 px-4 py-2.5 text-[14px] font-medium text-white shadow-sm transition-all hover:bg-accent-600 active:scale-[0.98] focus:outline-none focus:ring-4 focus:ring-accent-500/25 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {loading ? "Buscando..." : "Buscar"}
        </button>
      </form>

      {error && (
        <p role="alert" className="rounded-2xl bg-danger-50 px-5 py-4 text-[15px] text-danger-600">
          {error}
        </p>
      )}

      {!error && (
        <div className="overflow-hidden rounded-2xl bg-surface shadow-card">
          <table className="w-full text-left text-[14px]">
            <thead>
              <tr className="text-[12px] font-medium text-ink-500">
                <th className="px-5 py-3.5 font-medium">Data</th>
                <th className="px-5 py-3.5 font-medium">Origem</th>
                <th className="px-5 py-3.5 font-medium">Tipo</th>
                <th className="px-5 py-3.5 font-medium">Detalhe</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-ink-900/[0.06]">
              {loading && (
                <tr>
                  <td colSpan={4} className="px-5 py-8 text-center text-[14px] text-ink-500">
                    Buscando eventos...
                  </td>
                </tr>
              )}

              {!loading && hasSearched && events.length === 0 && (
                <tr>
                  <td colSpan={4} className="px-5 py-8 text-center text-[14px] text-ink-500">
                    Nenhum evento encontrado para os filtros informados.
                  </td>
                </tr>
              )}

              {!loading && !hasSearched && (
                <tr>
                  <td colSpan={4} className="px-5 py-8 text-center text-[14px] text-ink-500">
                    Use os filtros acima e clique em "Buscar" para consultar eventos.
                  </td>
                </tr>
              )}

              {!loading &&
                events.map((event) => (
                  <tr key={event.id} className="transition-colors hover:bg-ink-900/[0.025]">
                    <td className="whitespace-nowrap px-5 py-3.5 text-ink-600">
                      {new Date(event.created_at).toLocaleString("pt-BR")}
                    </td>
                    <td className="px-5 py-3.5">
                      <span
                        className={`inline-flex rounded-full px-2.5 py-1 text-[12px] font-medium ${sourceBadgeClass(
                          event.source
                        )}`}
                      >
                        {formatSource(event.source)}
                      </span>
                    </td>
                    <td className="px-5 py-3.5 font-medium text-ink-900">{event.event_type}</td>
                    <td className="px-5 py-3.5 text-ink-600">
                      {event.detail ? (
                        <details>
                          <summary className="cursor-pointer text-accent-500 hover:text-accent-600">
                            ver detalhe
                          </summary>
                          <pre className="mt-1 max-w-xs overflow-x-auto whitespace-pre-wrap rounded-lg bg-surface-muted p-2 text-[12px] text-ink-600">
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
            <div className="flex items-center justify-between bg-ink-900/[0.02] px-5 py-3.5 text-[13px] text-ink-600">
              <p>
                Mostrando {rangeStart}–{rangeEnd} de {total}
              </p>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => runSearch(Math.max(0, offset - PAGE_SIZE))}
                  disabled={!canGoPrev}
                  className="rounded-full bg-ink-900/[0.06] px-3.5 py-1.5 text-[13px] font-medium text-ink-700 transition-colors hover:bg-ink-900/[0.1] disabled:cursor-not-allowed disabled:opacity-50"
                >
                  Anterior
                </button>
                <button
                  type="button"
                  onClick={() => runSearch(offset + PAGE_SIZE)}
                  disabled={!canGoNext}
                  className="rounded-full bg-ink-900/[0.06] px-3.5 py-1.5 text-[13px] font-medium text-ink-700 transition-colors hover:bg-ink-900/[0.1] disabled:cursor-not-allowed disabled:opacity-50"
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
