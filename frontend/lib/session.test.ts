import { getSessionRole } from "./session";

// Mesma forma de token que o backend emite (PyJWT HS256): 3 partes
// separadas por ".", payload em base64url de um JSON com "role". Aqui so
// testamos a leitura do claim para a navegacao -- a assinatura nunca e
// checada neste arquivo (nem precisa: ver comentario em session.ts).
function fakeJwt(payload: object): string {
  const base64url = (obj: object) =>
    Buffer.from(JSON.stringify(obj)).toString("base64").replaceAll("+", "-").replaceAll("/", "_").replaceAll("=", "");
  return `${base64url({ alg: "HS256", typ: "JWT" })}.${base64url(payload)}.assinatura-fake`;
}

const { cookiesMock } = vi.hoisted(() => ({ cookiesMock: vi.fn() }));
vi.mock("next/headers", () => ({ cookies: cookiesMock }));

afterEach(() => {
  cookiesMock.mockReset();
});

test("returns the role claim from a valid session cookie", async () => {
  cookiesMock.mockResolvedValue({ get: () => ({ value: fakeJwt({ sub: "u1", role: "administrador" }) }) });
  expect(await getSessionRole()).toBe("administrador");
});

test("returns undefined when there is no session cookie", async () => {
  cookiesMock.mockResolvedValue({ get: () => undefined });
  expect(await getSessionRole()).toBeUndefined();
});

test("returns undefined for a garbage token instead of throwing", async () => {
  cookiesMock.mockResolvedValue({ get: () => ({ value: "nao-e-um-jwt" }) });
  expect(await getSessionRole()).toBeUndefined();
});

test("returns undefined when the payload segment is not valid JSON", async () => {
  cookiesMock.mockResolvedValue({ get: () => ({ value: "header.não-é-base64-json-válido.assinatura" }) });
  expect(await getSessionRole()).toBeUndefined();
});
