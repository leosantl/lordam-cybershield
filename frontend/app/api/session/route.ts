// frontend/app/api/session/route.ts — grava o access_token em cookie httpOnly (nunca em localStorage)
import { NextRequest, NextResponse } from "next/server";

export async function POST(req: NextRequest) {
  const { access_token } = await req.json();
  const res = NextResponse.json({ ok: true });
  res.cookies.set("lordam_session", access_token, { httpOnly: true, secure: true, sameSite: "strict" });
  return res;
}

export async function DELETE() {
  const res = NextResponse.json({ ok: true });
  res.cookies.delete("lordam_session");
  return res;
}
