// frontend/app/api/users/[id]/reactivate/route.ts — proxy server-side de
// POST /v1/users/{id}/reactivate (mesmo padrão de app/api/users/route.ts).
import { NextRequest, NextResponse } from "next/server";
import { backendUrl } from "@/lib/backend";

export async function POST(req: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const token = req.cookies.get("lordam_session")?.value;
  if (!token) {
    return NextResponse.json({ detail: "not authenticated" }, { status: 401 });
  }

  const { id } = await params;
  const res = await fetch(backendUrl(`/v1/users/${encodeURIComponent(id)}/reactivate`), {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
  });
  const body = await res.json();
  return NextResponse.json(body, { status: res.status });
}
