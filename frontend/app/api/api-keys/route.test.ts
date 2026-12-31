// frontend/app/api/api-keys/route.test.ts
import { NextRequest } from "next/server";
import { GET, POST } from "./route";

afterEach(() => {
  vi.unstubAllGlobals();
});

test("forwards Authorization header to the backend on GET", async () => {
  const fetchMock = vi.fn().mockResolvedValue({
    ok: true,
    status: 200,
    json: async () => [],
  });
  vi.stubGlobal("fetch", fetchMock);

  const req = new NextRequest("http://localhost/api/api-keys", {
    headers: { cookie: "lordam_session=token-abc" },
  });
  const res = await GET(req);

  expect(res.status).toBe(200);
  const [, calledInit] = fetchMock.mock.calls[0];
  expect(calledInit.headers.Authorization).toBe("Bearer token-abc");
});

test("GET returns 401 when there is no session cookie", async () => {
  const req = new NextRequest("http://localhost/api/api-keys");
  const res = await GET(req);
  expect(res.status).toBe(401);
});

test("POST forwards the payload and Authorization header to the backend", async () => {
  const fetchMock = vi.fn().mockResolvedValue({
    ok: true,
    status: 201,
    json: async () => ({ id: "1", name: "integração-x", api_key: "raw-key-value", expires_at: null }),
  });
  vi.stubGlobal("fetch", fetchMock);

  const req = new NextRequest("http://localhost/api/api-keys", {
    method: "POST",
    headers: { cookie: "lordam_session=token-abc", "Content-Type": "application/json" },
    body: JSON.stringify({ name: "integração-x" }),
  });
  const res = await POST(req);

  expect(res.status).toBe(201);
  const [calledUrl, calledInit] = fetchMock.mock.calls[0];
  expect(calledUrl).toContain("/v1/api-keys");
  expect(calledInit.headers.Authorization).toBe("Bearer token-abc");
  expect(JSON.parse(calledInit.body)).toEqual({ name: "integração-x" });
});

test("POST returns 401 when there is no session cookie", async () => {
  const req = new NextRequest("http://localhost/api/api-keys", {
    method: "POST",
    body: JSON.stringify({ name: "integração-x" }),
  });
  const res = await POST(req);
  expect(res.status).toBe(401);
});
