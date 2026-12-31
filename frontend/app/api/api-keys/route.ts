// frontend/app/api/api-keys/route.ts — proxy server-side: le o cookie
// httpOnly "lordam_session" e repassa como Authorization Bearer; o token
// nunca chega ao JavaScript do navegador (mesmo cuidado de
// frontend/app/api/alerts/route.ts e frontend/app/api/siem/events/route.ts).
import { NextRequest, NextResponse } from "next/server";

export async function GET(req: NextRequest) {
  const token = req.cookies.get("lordam_session")?.value;
  if (!token) {
    return NextResponse.json({ detail: "not authenticated" }, { status: 401 });
  }

  const backendUrl = `${process.env.NEXT_PUBLIC_API_URL}/v1/api-keys`;
  const res = await fetch(backendUrl, {
    headers: { Authorization: `Bearer ${token}` },
  });
  const body = await res.json();
  return NextResponse.json(body, { status: res.status });
}

export async function POST(req: NextRequest) {
  const token = req.cookies.get("lordam_session")?.value;
  if (!token) {
    return NextResponse.json({ detail: "not authenticated" }, { status: 401 });
  }

  const payload = await req.json();
  const backendUrl = `${process.env.NEXT_PUBLIC_API_URL}/v1/api-keys`;
  const res = await fetch(backendUrl, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const body = await res.json();
  return NextResponse.json(body, { status: res.status });
}
