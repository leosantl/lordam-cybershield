"use client";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import QRCode from "qrcode";
import { mfaSetup, mfaVerify } from "@/lib/api";

export default function MfaPage() {
  const router = useRouter();
  const [totpCode, setTotpCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [enrollment, setEnrollment] = useState<{ qr: string; secret: string } | null>(null);
  const [enrolling, setEnrolling] = useState(false);
  const setupStarted = useRef(false);

  // Primeiro acesso: gera o segredo e mostra o QR code. O ref evita duas
  // chamadas (o modo estrito do React executa o efeito duas vezes em dev).
  // O QR é desenhado no próprio navegador: o segredo não vai para terceiros.
  useEffect(() => {
    if (setupStarted.current || !sessionStorage.getItem("mfa_setup_required")) return;
    setupStarted.current = true;
    setEnrolling(true);
    (async () => {
      try {
        const { otpauth_url } = await mfaSetup(sessionStorage.getItem("mfa_challenge_token") ?? "");
        const secret = new URL(otpauth_url).searchParams.get("secret") ?? "";
        setEnrollment({ secret, qr: await QRCode.toDataURL(otpauth_url, { width: 200, margin: 1 }) });
      } catch (err) {
        setError((err as Error).message);
      }
    })();
  }, []);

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
      sessionStorage.removeItem("mfa_setup_required");
      router.push("/");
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
              <rect x="5" y="10.5" width="14" height="10" rx="2.5" stroke="currentColor" strokeWidth="1.6" />
              <path d="M8 10.5V8a4 4 0 0 1 8 0v2.5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
              <circle cx="12" cy="15" r="1.4" fill="currentColor" />
            </svg>
          </div>
          <p className="text-[13px] font-semibold uppercase tracking-[0.12em] text-ink-500">
            LORDAM CyberShield
          </p>
          <h1 className="mt-1.5 text-[28px] font-semibold tracking-tight text-ink-900">
            Verificação em duas etapas
          </h1>
          <p className="mt-2 text-[15px] text-ink-500">
            {enrolling
              ? "Primeiro acesso: leia o QR code com um aplicativo autenticador (Google Authenticator, Microsoft Authenticator, 1Password) e digite o código de 6 dígitos."
              : "Informe o código gerado pelo seu aplicativo autenticador."}
          </p>
        </div>

        <form
          className="space-y-3 rounded-[1.25rem] bg-surface p-6 shadow-card"
          onSubmit={handleSubmit}
          noValidate
        >
          {enrollment && (
            <div className="flex flex-col items-center gap-2 pb-2 text-center">
              {/* data URL gerada no navegador: next/image não se aplica */}
              <img src={enrollment.qr} alt="QR code do autenticador" width={200} height={200} />
              <p className="text-[12px] text-ink-500">Sem câmera? Digite esta chave no aplicativo:</p>
              <code className="select-all break-all rounded-lg bg-surface-muted px-2.5 py-1.5 text-[13px] text-ink-900">
                {enrollment.secret}
              </code>
            </div>
          )}
          <div>
            <label htmlFor="totpCode" className="mb-1.5 block text-[13px] font-medium text-ink-600">
              Código de autenticação
            </label>
            <input
              id="totpCode"
              name="totpCode"
              type="text"
              inputMode="numeric"
              autoComplete="one-time-code"
              required
              className="w-full rounded-xl border border-transparent bg-surface-muted px-3.5 py-2.5 text-center text-[20px] font-medium tracking-[0.3em] text-ink-900 transition-shadow placeholder:tracking-normal placeholder:text-ink-400 placeholder:font-normal focus:border-accent-500 focus:bg-surface focus:outline-none focus:ring-4 focus:ring-accent-500/15"
              placeholder="000000"
              value={totpCode}
              onChange={(e) => setTotpCode(e.target.value)}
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
            {submitting ? "Verificando..." : "Verificar"}
          </button>
        </form>
      </div>
    </main>
  );
}
