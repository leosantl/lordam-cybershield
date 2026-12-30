// frontend/app/api/alerts/route.test.ts
import { NextRequest } from "next/server";
import { GET } from "./route";

test("forwards Authorization header to the backend", async () => {
  const fetchMock = vi.fn().mockResolvedValue({
    ok: true,
    status: 200,
    json: async () => ({ items: [], total: 0 }),
  });
  vi.stubGlobal("fetch", fetchMock);

  const req = new NextRequest("http://localhost/api/alerts", {
    headers: { cookie: "lordam_session=token-abc" },
  });
  const res = await GET(req);

  expect(res.status).toBe(200);
  const [, calledInit] = fetchMock.mock.calls[0];
  expect(calledInit.headers.Authorization).toBe("Bearer token-abc");

  vi.unstubAllGlobals();
});

test("returns 401 when there is no session cookie", async () => {
  const req = new NextRequest("http://localhost/api/alerts");
  const res = await GET(req);
  expect(res.status).toBe(401);
});
