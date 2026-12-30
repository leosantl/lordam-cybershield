// frontend/lib/session.ts — le o papel (role) do token de sessao, so para
// decidir o que mostrar na navegacao (server component). Nunca usado para
// autorizar nada: toda chamada de API e validada de novo no backend
// (require_permission), entao decodificar sem checar a assinatura aqui e
// seguro -- o pior caso de um cookie adulterado e mostrar/esconder um link
// errado, nunca conceder acesso a dado nenhum.
import { cookies } from "next/headers";

export async function getSessionRole(): Promise<string | undefined> {
  const token = (await cookies()).get("lordam_session")?.value;
  if (!token) return undefined;

  const payloadSegment = token.split(".")[1];
  if (!payloadSegment) return undefined;

  try {
    const base64 = payloadSegment.replaceAll("-", "+").replaceAll("_", "/");
    const json = Buffer.from(base64, "base64").toString("utf-8");
    const claims = JSON.parse(json);
    return typeof claims.role === "string" ? claims.role : undefined;
  } catch {
    return undefined;
  }
}
