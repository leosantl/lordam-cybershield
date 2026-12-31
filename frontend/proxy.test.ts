import { NextRequest } from "next/server";
import { proxy } from "./proxy";

function request(exp?: number) {
  const payload = Buffer.from(JSON.stringify({ exp })).toString("base64url");
  const headers = exp === undefined ? undefined : { cookie: `lordam_session=a.${payload}.b` };
  return new NextRequest("http://localhost/alertas", { headers });
}

test("redirects to /login without a session", () => {
  const res = proxy(request());
  expect(res.status).toBe(307);
  expect(new URL(res.headers.get("location")!).pathname).toBe("/login");
});

test("redirects to /login when the session expired", () => {
  expect(proxy(request(Math.floor(Date.now() / 1000) - 10)).status).toBe(307);
});

test("lets a valid session through", () => {
  expect(proxy(request(Math.floor(Date.now() / 1000) + 600)).status).toBe(200);
});
