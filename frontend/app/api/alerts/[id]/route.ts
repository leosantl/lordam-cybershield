// frontend/app/api/alerts/[id]/route.ts — mesmo padrao de proxy de
// frontend/app/api/alerts/route.ts, para PATCH /v1/alerts/{id}.
import { NextRequest, NextResponse } from "next/server";
import { backendUrl } from "@/lib/backend";

export async function PATCH(req: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const token = req.cookies.get("lordam_session")?.value;
  if (!token) {
    return NextResponse.json({ detail: "not authenticated" }, { status: 401 });
  }

  const { id } = await params;
  const payload = await req.json();
  const url = backendUrl(`/v1/alerts/${id}`);
  const res = await fetch(url, {
    method: "PATCH",
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const body = await res.json();
  return NextResponse.json(body, { status: res.status });
}
