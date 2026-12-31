// frontend/app/api/api-keys/[id]/route.test.ts
import { NextRequest } from "next/server";
import { DELETE } from "./route";

afterEach(() => {
  vi.unstubAllGlobals();
});

test("forwards Authorization header and returns 204 with no body on success", async () => {
  const fetchMock = vi.fn().mockResolvedValue({ ok: true, status: 204 });
  vi.stubGlobal("fetch", fetchMock);

  const req = new NextRequest("http://localhost/api/api-keys/1", {
    method: "DELETE",
    headers: { cookie: "lordam_session=token-abc" },
  });
  const res = await DELETE(req, { params: Promise.resolve({ id: "1" }) });

  expect(res.status).toBe(204);
  const [calledUrl, calledInit] = fetchMock.mock.calls[0];
  expect(calledUrl).toContain("/v1/api-keys/1");
  expect(calledInit.headers.Authorization).toBe("Bearer token-abc");
});

test("forwards a 404 body from the backend when the key does not exist", async () => {
  const fetchMock = vi.fn().mockResolvedValue({
    ok: false,
    status: 404,
    json: async () => ({ detail: "api key nao encontrada" }),
  });
  vi.stubGlobal("fetch", fetchMock);

  const req = new NextRequest("http://localhost/api/api-keys/missing", {
    method: "DELETE",
    headers: { cookie: "lordam_session=token-abc" },
  });
  const res = await DELETE(req, { params: Promise.resolve({ id: "missing" }) });

  expect(res.status).toBe(404);
});

test("returns 401 when there is no session cookie", async () => {
  const req = new NextRequest("http://localhost/api/api-keys/1", { method: "DELETE" });
  const res = await DELETE(req, { params: Promise.resolve({ id: "1" }) });
  expect(res.status).toBe(401);
});
