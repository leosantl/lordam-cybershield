"use client";
import { useEffect, useState } from "react";

type UserItem = {
  id: string;
  email: string;
  tenant_id: string;
  is_active?: boolean;
};

const ROLE_OPTIONS = [
  { value: "administrador", label: "Administrador" },
  { value: "analista", label: "Analista" },
  { value: "cliente", label: "Cliente" },
];

export default function UsuariosPage() {
  const [users, setUsers] = useState<UserItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [forbidden, setForbidden] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState("cliente");
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  async function loadUsers() {
    setLoading(true);
    setForbidden(false);
    setError(null);
    try {
      const res = await fetch("/api/users");
      if (res.status === 403) {
        setForbidden(true);
        return;
      }
      if (!res.ok) {
        setError("Não foi possível carregar os usuários. Tente novamente.");
        setUsers([]);
        return;
      }
      setUsers(await res.json());
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadUsers();
  }, []);

  async function reactivate(id: string) {
    setActionError(null);
    const res = await fetch(`/api/users/${id}/reactivate`, { method: "POST" });
    if (!res.ok) {
      setActionError("Não foi possível reativar a conta. Tente novamente.");
      return;
    }
    await loadUsers();
  }

  async function handleSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setFormError(null);
    setSubmitting(true);
    try {
      const res = await fetch("/api/users", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password, role }),
      });
      if (!res.ok) {
        setFormError(
          res.status === 409
            ? "Não foi possível criar o usuário: esse email já está cadastrado."
            : "Não foi possível criar o usuário. Use um email válido e uma senha de pelo menos 8 caracteres."
        );
        return;
      }
      setEmail("");
      setPassword("");
      setRole("cliente");
      await loadUsers();
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="space-y-6">
      <header>
        <h1 className="text-4xl font-semibold text-ink-900">Usuários</h1>
        <p className="mt-1.5 text-[15px] text-ink-500">
          Usuários com acesso ao tenant e seus convites.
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
            <label htmlFor="newUserEmail" className="mb-1.5 block text-[13px] font-medium text-ink-600">
              Email
            </label>
            <input
              id="newUserEmail"
              type="email"
              autoComplete="off"
              required
              className="w-full rounded-xl border border-transparent bg-surface-muted px-3.5 py-2 text-[14px] text-ink-900 transition-shadow focus:border-accent-500 focus:bg-surface focus:outline-none focus:ring-4 focus:ring-accent-500/15"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>
          <div>
            <label htmlFor="newUserPassword" className="mb-1.5 block text-[13px] font-medium text-ink-600">
              Senha inicial
            </label>
            <input
              id="newUserPassword"
              type="password"
              autoComplete="new-password"
              required
              className="rounded-xl border border-transparent bg-surface-muted px-3.5 py-2 text-[14px] text-ink-900 transition-shadow focus:border-accent-500 focus:bg-surface focus:outline-none focus:ring-4 focus:ring-accent-500/15"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>
          <div>
            <label htmlFor="newUserRole" className="mb-1.5 block text-[13px] font-medium text-ink-600">
              Papel
            </label>
            <select
              id="newUserRole"
              className="rounded-xl border border-transparent bg-surface-muted px-3.5 py-2 text-[14px] text-ink-900 transition-shadow focus:border-accent-500 focus:bg-surface focus:outline-none focus:ring-4 focus:ring-accent-500/15"
              value={role}
              onChange={(e) => setRole(e.target.value)}
            >
              {ROLE_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>
          <button
            type="submit"
            disabled={submitting}
            className="rounded-full bg-accent-500 px-4 py-2.5 text-[14px] font-medium text-white shadow-sm transition-all hover:bg-accent-600 active:scale-[0.98] focus:outline-none focus:ring-4 focus:ring-accent-500/25 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {submitting ? "Convidando..." : "Convidar usuário"}
          </button>

          {formError && (
            <p role="alert" className="w-full rounded-xl bg-danger-50 px-3.5 py-2.5 text-[13px] text-danger-600">
              {formError}
            </p>
          )}
        </form>
      )}

      {!forbidden && error && (
        <p role="alert" className="rounded-2xl bg-danger-50 px-5 py-4 text-[15px] text-danger-600">
          {error}
        </p>
      )}

      {actionError && (
        <p role="alert" className="rounded-2xl bg-danger-50 px-5 py-4 text-[15px] text-danger-600">
          {actionError}
        </p>
      )}

      {!forbidden && !error && (
        <div className="overflow-hidden rounded-2xl bg-surface shadow-card">
          <table className="w-full text-left text-[14px]">
            <thead>
              <tr className="text-[12px] font-medium text-ink-500">
                <th className="px-5 py-3.5 font-medium">Email</th>
                <th className="px-5 py-3.5 font-medium">ID</th>
                <th className="px-5 py-3.5 font-medium">Situação</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-ink-900/[0.06]">
              {loading && (
                <tr>
                  <td colSpan={3} className="px-5 py-8 text-center text-[14px] text-ink-500">
                    Carregando usuários...
                  </td>
                </tr>
              )}

              {!loading && users.length === 0 && (
                <tr>
                  <td colSpan={3} className="px-5 py-8 text-center text-[14px] text-ink-500">
                    Nenhum usuário cadastrado.
                  </td>
                </tr>
              )}

              {!loading &&
                users.map((u) => (
                  <tr key={u.id} className="transition-colors hover:bg-ink-900/[0.025]">
                    <td className="px-5 py-3.5 font-medium text-ink-900">{u.email}</td>
                    <td className="px-5 py-3.5 text-ink-500">{u.id}</td>
                    <td className="px-5 py-3.5">
                      {u.is_active === false ? (
                        <span className="flex items-center gap-3">
                          <span className="font-medium text-danger-600">Suspensa</span>
                          <button
                            type="button"
                            onClick={() => reactivate(u.id)}
                            className="rounded-full bg-accent-500 px-3 py-1 text-[13px] font-medium text-white hover:bg-accent-600 focus:outline-none focus:ring-4 focus:ring-accent-500/25"
                          >
                            Reativar
                          </button>
                        </span>
                      ) : (
                        <span className="text-ink-500">Ativa</span>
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
