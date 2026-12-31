// frontend/app/api/dashboard/summary/route.ts — proxy server-side: le o
// cookie httpOnly "lordam_session" e repassa como Authorization Bearer; o
// token nunca chega ao JavaScript do navegador (mesmo cuidado de
// frontend/app/api/alerts/route.ts e frontend/app/api/siem/events/route.ts).
import { NextRequest, NextResponse } from "next/server";
import { backendUrl } from "@/lib/backend";

export async function GET(req: NextRequest) {
  const token = req.cookies.get("lordam_session")?.value;
  if (!token) {
    return NextResponse.json({ detail: "not authenticated" }, { status: 401 });
  }

  const url = backendUrl(`/v1/dashboard/summary`);
  const res = await fetch(url, {
    headers: { Authorization: `Bearer ${token}` },
  });
  const body = await res.json();
  return NextResponse.json(body, { status: res.status });
}
