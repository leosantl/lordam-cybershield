// frontend/proxy.ts — sem sessão válida, as páginas do painel levam ao login.
// Só decide navegação: a autorização de verdade é feita pelo backend em cada
// chamada (a assinatura do token não é conferida aqui).
import { NextRequest, NextResponse } from "next/server";
import { readClaims } from "@/lib/session";

export function proxy(req: NextRequest) {
  const exp = readClaims(req.cookies.get("lordam_session")?.value)?.exp;
  if (typeof exp === "number" && exp * 1000 > Date.now()) {
    return NextResponse.next();
  }
  // Location relativo: atrás do proxy reverso, req.url traz o endereço
  // interno do container, não o domínio público.
  return new NextResponse(null, { status: 307, headers: { Location: "/login" } });
}

export const config = {
  matcher: ["/((?!api|login|_next/static|_next/image|favicon.ico).*)"],
};
