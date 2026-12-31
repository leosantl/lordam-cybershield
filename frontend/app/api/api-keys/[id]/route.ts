// frontend/app/api/api-keys/[id]/route.ts — mesmo padrao de proxy de
// frontend/app/api/api-keys/route.ts, para DELETE /v1/api-keys/{id}.
// DELETE /v1/api-keys/{id} responde 204 sem corpo (sucesso) ou 404 com
// corpo JSON (nao encontrada) -- por isso nao da para chamar res.json()
// incondicionalmente como nos outros proxies.
import { NextRequest, NextResponse } from "next/server";

export async function DELETE(req: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const token = req.cookies.get("lordam_session")?.value;
  if (!token) {
    return NextResponse.json({ detail: "not authenticated" }, { status: 401 });
  }

  const { id } = await params;
  const backendUrl = `${process.env.NEXT_PUBLIC_API_URL}/v1/api-keys/${id}`;
  const res = await fetch(backendUrl, {
    method: "DELETE",
    headers: { Authorization: `Bearer ${token}` },
  });

  if (res.status === 204) {
    return new NextResponse(null, { status: 204 });
  }
  const body = await res.json();
  return NextResponse.json(body, { status: res.status });
}
