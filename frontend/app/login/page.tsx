"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { loginStep1 } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const result = await loginStep1(email, password);
      // O mfa_challenge_token vai em sessionStorage (nunca na URL/historico
      // do navegador) para a proxima etapa ler em /login/mfa.
      sessionStorage.setItem("mfa_challenge_token", result.mfa_challenge_token);
      sessionStorage.setItem("mfa_setup_required", result.mfa_setup_required ? "1" : "");
      router.push("/login/mfa");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="flex min-h-screen flex-col items-center justify-center bg-surface-subtle px-6 py-10">
      <div className="w-full max-w-[380px]">
        <div className="mb-8 flex flex-col items-center text-center">
          <div className="mb-5 flex h-14 w-14 items-center justify-center rounded-[1.1rem] bg-ink-900 shadow-card">
            <svg viewBox="0 0 24 24" fill="none" className="h-7 w-7 text-white" aria-hidden="true">
              <path
                d="M12 2.5 4 6v5.5c0 5.2 3.4 9.4 8 10.5 4.6-1.1 8-5.3 8-10.5V6l-8-3.5Z"
                stroke="currentColor"
                strokeWidth="1.6"
                strokeLinejoin="round"
              />
              <path
                d="M9 12.2l2 2 4-4.2"
                stroke="currentColor"
                strokeWidth="1.6"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </div>
          <p className="text-[13px] font-semibold uppercase tracking-[0.12em] text-ink-500">
            LORDAM CyberShield
          </p>
          <h1 className="mt-1.5 text-[28px] font-semibold tracking-tight text-ink-900">Entrar</h1>
          <p className="mt-2 text-[15px] text-ink-500">
            Informe suas credenciais para acessar a plataforma.
          </p>
        </div>

        <form
          className="space-y-3 rounded-[1.25rem] bg-surface p-6 shadow-card"
          onSubmit={handleSubmit}
          noValidate
        >
          <div>
            <label htmlFor="email" className="mb-1.5 block text-[13px] font-medium text-ink-600">
              Email
            </label>
            <input
              id="email"
              name="email"
              type="email"
              autoComplete="username"
              required
              className="w-full rounded-xl border border-transparent bg-surface-muted px-3.5 py-2.5 text-[15px] text-ink-900 transition-shadow placeholder:text-ink-400 focus:border-accent-500 focus:bg-surface focus:outline-none focus:ring-4 focus:ring-accent-500/15"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>

          <div>
            <label htmlFor="password" className="mb-1.5 block text-[13px] font-medium text-ink-600">
              Senha
            </label>
            <input
              id="password"
              name="password"
              type="password"
              autoComplete="current-password"
              required
              className="w-full rounded-xl border border-transparent bg-surface-muted px-3.5 py-2.5 text-[15px] text-ink-900 transition-shadow placeholder:text-ink-400 focus:border-accent-500 focus:bg-surface focus:outline-none focus:ring-4 focus:ring-accent-500/15"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>

          {error && (
            <p role="alert" className="rounded-xl bg-danger-50 px-3.5 py-2.5 text-[13px] text-danger-600">
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="mt-1 w-full rounded-full bg-accent-500 px-4 py-2.5 text-[15px] font-medium text-white shadow-sm transition-all hover:bg-accent-600 focus:outline-none focus:ring-4 focus:ring-accent-500/25 active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-60"
          >
            {submitting ? "Entrando..." : "Entrar"}
          </button>
        </form>
      </div>
    </main>
  );
}
