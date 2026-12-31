import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import UsuariosPage from "./page";

function mockFetchSequence(responses: Array<{ ok: boolean; status: number; json: () => Promise<unknown> }>) {
  const fetchMock = vi.fn();
  responses.forEach((r) => fetchMock.mockResolvedValueOnce(r));
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

test("loads and renders users on mount", async () => {
  mockFetchSequence([
    { ok: true, status: 200, json: async () => [{ id: "1", email: "admin@lordam.com", tenant_id: "t1" }] },
  ]);

  render(<UsuariosPage />);
  await waitFor(() => expect(screen.getByText(/admin@lordam\.com/i)).toBeInTheDocument());
});

test("shows an empty-state message when there are no users", async () => {
  mockFetchSequence([{ ok: true, status: 200, json: async () => [] }]);

  render(<UsuariosPage />);
  await waitFor(() => expect(screen.getByText(/nenhum usu[áa]rio/i)).toBeInTheDocument());
});

test("shows the forbidden message for a role without access", async () => {
  mockFetchSequence([{ ok: false, status: 403, json: async () => ({}) }]);

  render(<UsuariosPage />);
  await waitFor(() =>
    expect(screen.getByRole("alert")).toHaveTextContent(/nenhum m[óo]dulo dispon[íi]vel para o seu perfil/i)
  );
});

test("inviting a user calls POST and reloads the list", async () => {
  const fetchMock = mockFetchSequence([
    { ok: true, status: 200, json: async () => [] },
    { ok: true, status: 201, json: async () => ({ id: "2", email: "novo@lordam.com", tenant_id: "t1" }) },
    { ok: true, status: 200, json: async () => [{ id: "2", email: "novo@lordam.com", tenant_id: "t1" }] },
  ]);

  render(<UsuariosPage />);
  await waitFor(() => expect(screen.getByText(/nenhum usu[áa]rio/i)).toBeInTheDocument());

  fireEvent.change(screen.getByLabelText(/email/i), { target: { value: "novo@lordam.com" } });
  fireEvent.change(screen.getByLabelText(/senha inicial/i), { target: { value: "senha12345" } });
  fireEvent.click(screen.getByRole("button", { name: /convidar usu[áa]rio/i }));

  await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(3));
  const [, postInit] = fetchMock.mock.calls[1];
  expect(JSON.parse(postInit.body)).toEqual({ email: "novo@lordam.com", password: "senha12345", role: "cliente" });
  await waitFor(() => expect(screen.getByText(/novo@lordam\.com/i)).toBeInTheDocument());
});

test("shows a generic error message when the invite fails", async () => {
  mockFetchSequence([
    { ok: true, status: 200, json: async () => [] },
    { ok: false, status: 400, json: async () => ({}) },
  ]);

  render(<UsuariosPage />);
  await waitFor(() => expect(screen.getByText(/nenhum usu[áa]rio/i)).toBeInTheDocument());

  fireEvent.change(screen.getByLabelText(/email/i), { target: { value: "novo@lordam.com" } });
  fireEvent.change(screen.getByLabelText(/senha inicial/i), { target: { value: "senha12345" } });
  fireEvent.click(screen.getByRole("button", { name: /convidar usu[áa]rio/i }));

  await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent(/n[ãa]o foi poss[íi]vel/i));
});
