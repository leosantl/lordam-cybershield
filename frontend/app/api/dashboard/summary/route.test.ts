// frontend/app/api/dashboard/summary/route.test.ts
import { NextRequest } from "next/server";
import { GET } from "./route";

test("forwards Authorization header to the backend", async () => {
  const fetchMock = vi.fn().mockResolvedValue({
    ok: true,
    status: 200,
    json: async () => ({
      period_hours: 24,
      alerts: { aberto: 0, reconhecido: 0, resolvido: 0 },
      notifications: { pendente: 0, enviado: 0, falhou: 0, falhou_definitivo: 0 },
      siem_event_count: 0,
      siem_unavailable: false,
    }),
  });
  vi.stubGlobal("fetch", fetchMock);

  const req = new NextRequest("http://localhost/api/dashboard/summary", {
    headers: { cookie: "lordam_session=token-abc" },
  });
  const res = await GET(req);

  expect(res.status).toBe(200);
  const [, calledInit] = fetchMock.mock.calls[0];
  expect(calledInit.headers.Authorization).toBe("Bearer token-abc");

  vi.unstubAllGlobals();
});

test("returns 401 when there is no session cookie", async () => {
  const req = new NextRequest("http://localhost/api/dashboard/summary");
  const res = await GET(req);
  expect(res.status).toBe(401);
});

test("forwards 403 from the backend as-is", async () => {
  const fetchMock = vi.fn().mockResolvedValue({
    ok: false,
    status: 403,
    json: async () => ({ detail: "permissao negada" }),
  });
  vi.stubGlobal("fetch", fetchMock);

  const req = new NextRequest("http://localhost/api/dashboard/summary", {
    headers: { cookie: "lordam_session=token-abc" },
  });
  const res = await GET(req);
  expect(res.status).toBe(403);

  vi.unstubAllGlobals();
});
