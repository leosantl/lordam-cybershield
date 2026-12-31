// frontend/lib/session.ts — le o papel (role) do token de sessao, so para
// decidir o que mostrar na navegacao (server component). Nunca usado para
// autorizar nada: toda chamada de API e validada de novo no backend
// (require_permission), entao decodificar sem checar a assinatura aqui e
// seguro -- o pior caso de um cookie adulterado e mostrar/esconder um link
// errado, nunca conceder acesso a dado nenhum.
import { cookies } from "next/headers";

export async function getSessionRole(): Promise<string | undefined> {
  const claims = readClaims((await cookies()).get("lordam_session")?.value);
  return typeof claims?.role === "string" ? claims.role : undefined;
}

export async function getSessionExpiry(): Promise<number | undefined> {
  const claims = readClaims((await cookies()).get("lordam_session")?.value);
  return typeof claims?.exp === "number" ? claims.exp : undefined;
}

export function readClaims(token: string | undefined): Record<string, unknown> | undefined {
  if (!token) return undefined;

  const payloadSegment = token.split(".")[1];
  if (!payloadSegment) return undefined;

  try {
    const base64 = payloadSegment.replaceAll("-", "+").replaceAll("_", "/");
    return JSON.parse(Buffer.from(base64, "base64").toString("utf-8"));
  } catch {
    return undefined;
  }
}
