import { render, screen, waitFor } from "@testing-library/react";
import DashboardPage from "./page";

function mockFetchOnce(response: { ok: boolean; status: number; json: () => Promise<unknown> }) {
  const fetchMock = vi.fn().mockResolvedValueOnce(response);
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

test("loads and renders alert, siem and notification counts on mount", async () => {
  mockFetchOnce({
    ok: true,
    status: 200,
    json: async () => ({
      period_hours: 24,
      alerts: { aberto: 2, reconhecido: 1, resolvido: 3 },
      notifications: { pendente: 1, enviado: 4, falhou: 0, falhou_definitivo: 0 },
      siem_event_count: 57,
      siem_unavailable: false,
    }),
  });

  render(<DashboardPage />);

  await waitFor(() => expect(screen.getByText("2")).toBeInTheDocument());
  expect(screen.getByText("57")).toBeInTheDocument();
  expect(screen.getByText("4")).toBeInTheDocument();
});

test('shows "Indisponível" for SIEM events when siem_unavailable is true', async () => {
  mockFetchOnce({
    ok: true,
    status: 200,
    json: async () => ({
      period_hours: 24,
      alerts: { aberto: 0, reconhecido: 0, resolvido: 0 },
      notifications: { pendente: 0, enviado: 0, falhou: 0, falhou_definitivo: 0 },
      siem_event_count: null,
      siem_unavailable: true,
    }),
  });

  render(<DashboardPage />);
  await waitFor(() => expect(screen.getByText(/indispon[íi]vel/i)).toBeInTheDocument());
});

test("shows an access-denied message on 403 instead of empty cards", async () => {
  mockFetchOnce({ ok: false, status: 403, json: async () => ({ detail: "permissao negada" }) });

  render(<DashboardPage />);
  await waitFor(() =>
    expect(screen.getByRole("alert")).toHaveTextContent(/nenhum m[óo]dulo dispon[íi]vel para o seu perfil/i)
  );
});
