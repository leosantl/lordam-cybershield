// frontend/app/api/siem/events/route.test.ts
import { NextRequest } from "next/server";
import { GET } from "./route";

test("forwards query params and Authorization header to the backend", async () => {
  const fetchMock = vi.fn().mockResolvedValue({
    ok: true,
    status: 200,
    json: async () => ({ items: [], total: 0 }),
  });
  vi.stubGlobal("fetch", fetchMock);

  const req = new NextRequest("http://localhost/api/siem/events?event_type=auth.login_failed", {
    headers: { cookie: "lordam_session=token-abc" },
  });
  const res = await GET(req);

  expect(res.status).toBe(200);
  const [calledUrl, calledInit] = fetchMock.mock.calls[0];
  expect(calledUrl).toContain("event_type=auth.login_failed");
  expect(calledInit.headers.Authorization).toBe("Bearer token-abc");

  vi.unstubAllGlobals();
});

test("returns 401 when there is no session cookie", async () => {
  const req = new NextRequest("http://localhost/api/siem/events");
  const res = await GET(req);
  expect(res.status).toBe(401);
});
