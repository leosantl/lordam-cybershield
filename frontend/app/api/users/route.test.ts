// frontend/app/api/users/route.test.ts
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

  const req = new NextRequest("http://localhost/api/users", {
    headers: { cookie: "lordam_session=token-abc" },
  });
  const res = await GET(req);

  expect(res.status).toBe(200);
  const [, calledInit] = fetchMock.mock.calls[0];
  expect(calledInit.headers.Authorization).toBe("Bearer token-abc");
});

test("GET returns 401 when there is no session cookie", async () => {
  const req = new NextRequest("http://localhost/api/users");
  const res = await GET(req);
  expect(res.status).toBe(401);
});

test("POST forwards the payload and Authorization header to the backend", async () => {
  const fetchMock = vi.fn().mockResolvedValue({
    ok: true,
    status: 201,
    json: async () => ({ id: "1", email: "a@b.com", tenant_id: "t1" }),
  });
  vi.stubGlobal("fetch", fetchMock);

  const req = new NextRequest("http://localhost/api/users", {
    method: "POST",
    headers: { cookie: "lordam_session=token-abc", "Content-Type": "application/json" },
    body: JSON.stringify({ email: "a@b.com", password: "senha12345", role: "cliente" }),
  });
  const res = await POST(req);

  expect(res.status).toBe(201);
  const [calledUrl, calledInit] = fetchMock.mock.calls[0];
  expect(calledUrl).toContain("/v1/users");
  expect(calledInit.headers.Authorization).toBe("Bearer token-abc");
  expect(JSON.parse(calledInit.body)).toEqual({ email: "a@b.com", password: "senha12345", role: "cliente" });
});

test("POST returns 401 when there is no session cookie", async () => {
  const req = new NextRequest("http://localhost/api/users", {
    method: "POST",
    body: JSON.stringify({ email: "a@b.com", password: "senha12345", role: "cliente" }),
  });
  const res = await POST(req);
  expect(res.status).toBe(401);
});
