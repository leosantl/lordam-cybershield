"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { mfaVerify } from "@/lib/api";

export default function MfaPage() {
  const router = useRouter();
  const [totpCode, setTotpCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const mfaChallengeToken = sessionStorage.getItem("mfa_challenge_token") ?? "";
      const result = await mfaVerify(mfaChallengeToken, totpCode);
      // O access_token nunca toca localStorage: vai direto para um cookie
      // httpOnly via a rota de sessao do proprio Next.js.
      await fetch("/api/session", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ access_token: result.access_token }),
      });
      sessionStorage.removeItem("mfa_challenge_token");
      router.push("/");
    } catch {
      setError("Código inválido. Verifique o aplicativo autenticador e tente novamente.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-sm flex-col justify-center px-6 py-10">
      <header className="mb-8">
        <p className="text-sm font-medium uppercase tracking-wide text-accent-600">
          LORDAM
        </p>
        <h1 className="mt-1 text-2xl font-semibold text-ink-900">Verificação em duas etapas</h1>
        <p className="mt-2 text-sm text-ink-600">
          Informe o código gerado pelo seu aplicativo autenticador.
        </p>
      </header>

      <form className="space-y-4" onSubmit={handleSubmit} noValidate>
        <div>
          <label htmlFor="totpCode" className="block text-sm font-medium text-ink-700">
            Código de autenticação
          </label>
          <input
            id="totpCode"
            name="totpCode"
            type="text"
            inputMode="numeric"
            autoComplete="one-time-code"
            required
            className="mt-1 w-full rounded-md border border-surface-border bg-surface px-3 py-2 text-sm text-ink-900 focus:border-accent-500 focus:outline-none focus:ring-2 focus:ring-accent-500/40"
            value={totpCode}
            onChange={(e) => setTotpCode(e.target.value)}
          />
        </div>

        {error && (
          <p role="alert" className="text-sm text-danger-600">
            {error}
          </p>
        )}

        <button
          type="submit"
          disabled={submitting}
          className="w-full rounded-md bg-accent-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-accent-700 focus:outline-none focus:ring-2 focus:ring-accent-500/40 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {submitting ? "Verificando..." : "Verificar"}
        </button>
      </form>
    </main>
  );
}
