import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import ChavesApiPage from "./page";

function mockFetchSequence(responses: Array<{ ok: boolean; status: number; json?: () => Promise<unknown> }>) {
  const fetchMock = vi.fn();
  responses.forEach((r) => fetchMock.mockResolvedValueOnce(r));
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

test("loads and renders api keys on mount", async () => {
  mockFetchSequence([
    {
      ok: true,
      status: 200,
      json: async () => [
        { id: "1", name: "integração-siem", is_active: true, expires_at: null, created_at: "2026-01-01T00:00:00Z" },
      ],
    },
  ]);

  render(<ChavesApiPage />);
  await waitFor(() => expect(screen.getByText(/integração-siem/i)).toBeInTheDocument());
  expect(screen.getByText(/^ativa$/i)).toBeInTheDocument();
});

test("shows an empty-state message when there are no keys", async () => {
  mockFetchSequence([{ ok: true, status: 200, json: async () => [] }]);

  render(<ChavesApiPage />);
  await waitFor(() => expect(screen.getByText(/nenhuma chave de api/i)).toBeInTheDocument());
});

test("shows the forbidden message for a role without access", async () => {
  mockFetchSequence([{ ok: false, status: 403, json: async () => ({}) }]);

  render(<ChavesApiPage />);
  await waitFor(() =>
    expect(screen.getByRole("alert")).toHaveTextContent(/nenhum m[óo]dulo dispon[íi]vel para o seu perfil/i)
  );
});

test("creating a key shows the raw key once and reloads the list", async () => {
  const fetchMock = mockFetchSequence([
    { ok: true, status: 200, json: async () => [] },
    { ok: true, status: 201, json: async () => ({ id: "2", name: "nova-chave", api_key: "raw-secret-value", expires_at: null }) },
    {
      ok: true,
      status: 200,
      json: async () => [
        { id: "2", name: "nova-chave", is_active: true, expires_at: null, created_at: "2026-01-01T00:00:00Z" },
      ],
    },
  ]);

  render(<ChavesApiPage />);
  await waitFor(() => expect(screen.getByText(/nenhuma chave de api/i)).toBeInTheDocument());

  fireEvent.change(screen.getByLabelText(/nome da chave/i), { target: { value: "nova-chave" } });
  fireEvent.click(screen.getByRole("button", { name: /criar chave/i }));

  await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(3));
  expect(screen.getByText(/raw-secret-value/i)).toBeInTheDocument();
  await waitFor(() => expect(screen.getByText(/^nova-chave$/i)).toBeInTheDocument());
});

test("revoking a key calls DELETE and reloads the list", async () => {
  const fetchMock = mockFetchSequence([
    {
      ok: true,
      status: 200,
      json: async () => [
        { id: "1", name: "integração-siem", is_active: true, expires_at: null, created_at: "2026-01-01T00:00:00Z" },
      ],
    },
    { ok: true, status: 204 },
    {
      ok: true,
      status: 200,
      json: async () => [
        { id: "1", name: "integração-siem", is_active: false, expires_at: null, created_at: "2026-01-01T00:00:00Z" },
      ],
    },
  ]);

  render(<ChavesApiPage />);
  await waitFor(() => expect(screen.getByRole("button", { name: /revogar/i })).toBeInTheDocument());

  fireEvent.click(screen.getByRole("button", { name: /revogar/i }));

  await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(3));
  const [deleteUrl, deleteInit] = fetchMock.mock.calls[1];
  expect(deleteUrl).toBe("/api/api-keys/1");
  expect(deleteInit.method).toBe("DELETE");
  await waitFor(() => expect(screen.getByText(/^revogada$/i)).toBeInTheDocument());
});
