"use client";
import { useEffect, useState } from "react";

type ApiKeyItem = {
  id: string;
  name: string;
  is_active: boolean;
  expires_at: string | null;
  created_at: string;
};

export default function ChavesApiPage() {
  const [keys, setKeys] = useState<ApiKeyItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [forbidden, setForbidden] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [revokingId, setRevokingId] = useState<string | null>(null);

  const [name, setName] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [createdKey, setCreatedKey] = useState<string | null>(null);

  async function loadKeys() {
    setLoading(true);
    setForbidden(false);
    setError(null);
    try {
      const res = await fetch("/api/api-keys");
      if (res.status === 403) {
        setForbidden(true);
        return;
      }
      if (!res.ok) {
        setError("Não foi possível carregar as chaves de API. Tente novamente.");
        setKeys([]);
        return;
      }
      setKeys(await res.json());
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadKeys();
  }, []);

  async function handleSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setFormError(null);
    setCreatedKey(null);
    setSubmitting(true);
    try {
      const res = await fetch("/api/api-keys", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name }),
      });
      if (!res.ok) {
        setFormError("Não foi possível criar a chave. Tente novamente.");
        return;
      }
      const body = await res.json();
      setCreatedKey(body.api_key);
      setName("");
      await loadKeys();
    } finally {
      setSubmitting(false);
    }
  }

  async function handleRevoke(id: string) {
    setRevokingId(id);
    try {
      const res = await fetch(`/api/api-keys/${id}`, { method: "DELETE" });
      if (!res.ok && res.status !== 204) {
        setError("Não foi possível revogar a chave. Tente novamente.");
        return;
      }
      await loadKeys();
    } finally {
      setRevokingId(null);
    }
  }

  return (
    <main className="space-y-6">
      <header>
        <h1 className="text-4xl font-semibold text-ink-900">Chaves de API</h1>
        <p className="mt-1.5 text-[15px] text-ink-500">
          Chaves usadas por integrações para autenticar com a API do tenant.
        </p>
      </header>

      {forbidden && (
        <p role="alert" className="rounded-2xl bg-danger-50 px-5 py-4 text-[15px] text-danger-600">
          Nenhum módulo disponível para o seu perfil.
        </p>
      )}

      {!forbidden && (
        <form
          className="flex flex-wrap items-end gap-4 rounded-2xl bg-surface p-5 shadow-card"
          onSubmit={handleSubmit}
          noValidate
        >
          <div className="min-w-[14rem] flex-1">
            <label htmlFor="newKeyName" className="mb-1.5 block text-[13px] font-medium text-ink-600">
              Nome da chave
            </label>
            <input
              id="newKeyName"
              type="text"
              required
              placeholder="integração-siem-externo"
              className="w-full rounded-xl border border-transparent bg-surface-muted px-3.5 py-2 text-[14px] text-ink-900 transition-shadow placeholder:text-ink-400 focus:border-accent-500 focus:bg-surface focus:outline-none focus:ring-4 focus:ring-accent-500/15"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </div>
          <button
            type="submit"
            disabled={submitting}
            className="rounded-full bg-accent-500 px-4 py-2.5 text-[14px] font-medium text-white shadow-sm transition-all hover:bg-accent-600 active:scale-[0.98] focus:outline-none focus:ring-4 focus:ring-accent-500/25 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {submitting ? "Criando..." : "Criar chave"}
          </button>

          {formError && (
            <p role="alert" className="w-full rounded-xl bg-danger-50 px-3.5 py-2.5 text-[13px] text-danger-600">
              {formError}
            </p>
          )}
        </form>
      )}

      {createdKey && (
        <div role="status" className="space-y-2 rounded-2xl bg-warning-50 px-5 py-4 text-[14px] text-ink-900">
          <p className="font-medium text-warning-700">
            Copie esta chave agora — ela não será mostrada novamente.
          </p>
          <code className="block overflow-x-auto rounded-xl bg-surface px-3.5 py-2.5 text-[13px] text-ink-900">
            {createdKey}
          </code>
        </div>
      )}

      {!forbidden && error && (
        <p role="alert" className="rounded-2xl bg-danger-50 px-5 py-4 text-[15px] text-danger-600">
          {error}
        </p>
      )}

      {!forbidden && !error && (
        <div className="overflow-hidden rounded-2xl bg-surface shadow-card">
          <table className="w-full text-left text-[14px]">
            <thead>
              <tr className="text-[12px] font-medium text-ink-500">
                <th className="px-5 py-3.5 font-medium">Nome</th>
                <th className="px-5 py-3.5 font-medium">Status</th>
                <th className="px-5 py-3.5 font-medium">Expira em</th>
                <th className="px-5 py-3.5 font-medium">Criada em</th>
                <th className="px-5 py-3.5 font-medium">Ações</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-ink-900/[0.06]">
              {loading && (
                <tr>
                  <td colSpan={5} className="px-5 py-8 text-center text-[14px] text-ink-500">
                    Carregando chaves...
                  </td>
                </tr>
              )}

              {!loading && keys.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-5 py-8 text-center text-[14px] text-ink-500">
                    Nenhuma chave de API criada.
                  </td>
                </tr>
              )}

              {!loading &&
                keys.map((k) => (
                  <tr key={k.id} className="transition-colors hover:bg-ink-900/[0.025]">
                    <td className="px-5 py-3.5 font-medium text-ink-900">{k.name}</td>
                    <td className="px-5 py-3.5">
                      <span
                        className={`inline-flex rounded-full px-2.5 py-1 text-[12px] font-medium ${
                          k.is_active ? "bg-success-50 text-success-600" : "bg-surface-muted text-ink-500"
                        }`}
                      >
                        {k.is_active ? "Ativa" : "Revogada"}
                      </span>
                    </td>
                    <td className="px-5 py-3.5 text-ink-600">
                      {k.expires_at ? new Date(k.expires_at).toLocaleString("pt-BR") : "—"}
                    </td>
                    <td className="px-5 py-3.5 text-ink-600">
                      {new Date(k.created_at).toLocaleString("pt-BR")}
                    </td>
                    <td className="px-5 py-3.5">
                      {k.is_active && (
                        <button
                          type="button"
                          disabled={revokingId === k.id}
                          onClick={() => handleRevoke(k.id)}
                          className="rounded-full bg-danger-50 px-3.5 py-1.5 text-[13px] font-medium text-danger-600 transition-colors hover:bg-danger-100 disabled:cursor-not-allowed disabled:opacity-50"
                        >
                          Revogar
                        </button>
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
