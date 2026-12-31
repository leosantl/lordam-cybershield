import { NextRequest } from "next/server";
import { POST } from "./route";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

const params = { params: Promise.resolve({ id: "u1" }) };

test("forwards the session token to the internal backend URL", async () => {
  vi.stubEnv("API_INTERNAL_URL", "http://backend:8000");
  const fetchMock = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({ id: "u1" }) });
  vi.stubGlobal("fetch", fetchMock);

  const req = new NextRequest("http://localhost/api/users/u1/reactivate", {
    method: "POST",
    headers: { cookie: "lordam_session=token-abc" },
  });
  const res = await POST(req, params);

  expect(res.status).toBe(200);
  const [url, init] = fetchMock.mock.calls[0];
  expect(url).toBe("http://backend:8000/v1/users/u1/reactivate");
  expect(init.headers.Authorization).toBe("Bearer token-abc");
});

test("returns 401 without a session cookie", async () => {
  const req = new NextRequest("http://localhost/api/users/u1/reactivate", { method: "POST" });
  expect((await POST(req, params)).status).toBe(401);
});
