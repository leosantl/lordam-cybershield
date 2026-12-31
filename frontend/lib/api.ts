// Chamadas de autenticação feitas direto do navegador.
async function postAuth(path: string, payload: unknown, fallback: string) {
  const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (res.ok) return res.json();
  if (res.status === 429) throw new Error("Muitas tentativas. Aguarde um minuto e tente de novo.");
  const body = await res.json?.().catch(() => undefined);
  if (body?.detail === "invalid token") {
    throw new Error("O tempo desta etapa expirou. Volte ao login e entre novamente.");
  }
  if (body?.detail === "conta suspensa") {
    throw new Error("Conta suspensa. Peça a um administrador da sua empresa para reativá-la.");
  }
  throw new Error(fallback);
}

export function loginStep1(email: string, password: string) {
  return postAuth(
    "/v1/auth/login",
    { email, password },
    "Credenciais inválidas. Verifique o email e a senha e tente novamente."
  );
}

export function mfaSetup(mfaChallengeToken: string) {
  return postAuth(
    "/v1/auth/mfa/setup",
    { mfa_challenge_token: mfaChallengeToken },
    "Não foi possível iniciar o cadastro do autenticador. Volte ao login e tente novamente."
  );
}

export function mfaVerify(mfaChallengeToken: string, totpCode: string) {
  return postAuth(
    "/v1/auth/mfa/verify",
    { mfa_challenge_token: mfaChallengeToken, totp_code: totpCode },
    "Código inválido. Verifique o aplicativo autenticador e tente novamente."
  );
}
