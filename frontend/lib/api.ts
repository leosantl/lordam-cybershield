export async function loginStep1(email: string, password: string) {
  const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/v1/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (!res.ok) throw new Error("credenciais invalidas");
  return res.json();
}

export async function mfaVerify(mfaChallengeToken: string, totpCode: string) {
  const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/v1/auth/mfa/verify`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mfa_challenge_token: mfaChallengeToken, totp_code: totpCode }),
  });
  if (!res.ok) throw new Error("codigo mfa invalido");
  return res.json();
}
