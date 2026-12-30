// frontend/app/api/alerts/[id]/route.test.ts
import { NextRequest } from "next/server";
import { PATCH } from "./route";

test("forwards status payload and Authorization header to the backend", async () => {
  const fetchMock = vi.fn().mockResolvedValue({
    ok: true,
    status: 200,
    json: async () => ({ id: "1", status: "reconhecido" }),
  });
  vi.stubGlobal("fetch", fetchMock);

  const req = new NextRequest("http://localhost/api/alerts/1", {
    method: "PATCH",
    headers: { cookie: "lordam_session=token-abc" },
    body: JSON.stringify({ status: "reconhecido" }),
  });
  const res = await PATCH(req, { params: Promise.resolve({ id: "1" }) });

  expect(res.status).toBe(200);
  const [calledUrl, calledInit] = fetchMock.mock.calls[0];
  expect(calledUrl).toContain("/v1/alerts/1");
  expect(calledInit.headers.Authorization).toBe("Bearer token-abc");
  expect(JSON.parse(calledInit.body)).toEqual({ status: "reconhecido" });

  vi.unstubAllGlobals();
});

test("returns 401 when there is no session cookie", async () => {
  const req = new NextRequest("http://localhost/api/alerts/1", {
    method: "PATCH",
    body: JSON.stringify({ status: "reconhecido" }),
  });
  const res = await PATCH(req, { params: Promise.resolve({ id: "1" }) });
  expect(res.status).toBe(401);
});
