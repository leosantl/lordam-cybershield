import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import AlertasPage from "./page";

function mockFetchSequence(responses: Array<{ ok: boolean; status: number; json: () => Promise<unknown> }>) {
  const fetchMock = vi.fn();
  responses.forEach((r) => fetchMock.mockResolvedValueOnce(r));
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

test("loads and renders alerts on mount", async () => {
  mockFetchSequence([
    {
      ok: true,
      status: 200,
      json: async () => ({
        items: [
          { id: "1", rule_name: "auth.login_failed.burst", status: "aberto", event_count: 5,
            window_minutes: 10, first_seen: "2026-01-01T00:00:00Z", last_seen: "2026-01-01T00:05:00Z",
            resolved_at: null },
        ],
        total: 1,
      }),
    },
  ]);

  render(<AlertasPage />);
  await waitFor(() => expect(screen.getByText(/auth\.login_failed\.burst/i)).toBeInTheDocument());
  expect(screen.getByText(/^aberto$/i)).toBeInTheDocument();
});

test("shows an empty-state message when there are no alerts", async () => {
  mockFetchSequence([{ ok: true, status: 200, json: async () => ({ items: [], total: 0 }) }]);

  render(<AlertasPage />);
  await waitFor(() => expect(screen.getByText(/nenhum alerta/i)).toBeInTheDocument());
});

test("shows a generic error message when loading fails", async () => {
  mockFetchSequence([{ ok: false, status: 500, json: async () => ({}) }]);

  render(<AlertasPage />);
  await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent(/n[ãa]o foi poss[íi]vel/i));
});

test("acknowledging an open alert calls PATCH and reloads the list", async () => {
  const fetchMock = mockFetchSequence([
    {
      ok: true, status: 200,
      json: async () => ({
        items: [{ id: "1", rule_name: "auth.login_failed.burst", status: "aberto", event_count: 5,
          window_minutes: 10, first_seen: "2026-01-01T00:00:00Z", last_seen: "2026-01-01T00:05:00Z", resolved_at: null }],
        total: 1,
      }),
    },
    { ok: true, status: 200, json: async () => ({ id: "1", status: "reconhecido" }) },
    {
      ok: true, status: 200,
      json: async () => ({
        items: [{ id: "1", rule_name: "auth.login_failed.burst", status: "reconhecido", event_count: 5,
          window_minutes: 10, first_seen: "2026-01-01T00:00:00Z", last_seen: "2026-01-01T00:05:00Z", resolved_at: null }],
        total: 1,
      }),
    },
  ]);

  render(<AlertasPage />);
  await waitFor(() => expect(screen.getByRole("button", { name: /reconhecer/i })).toBeInTheDocument());

  fireEvent.click(screen.getByRole("button", { name: /reconhecer/i }));

  await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(3));
  const [patchUrl, patchInit] = fetchMock.mock.calls[1];
  expect(patchUrl).toBe("/api/alerts/1");
  expect(patchInit.method).toBe("PATCH");
  expect(JSON.parse(patchInit.body)).toEqual({ status: "reconhecido" });
});

test("shows the notification status badge when last_notification_status is present", async () => {
  mockFetchSequence([
    {
      ok: true,
      status: 200,
      json: async () => ({
        items: [
          { id: "1", rule_name: "auth.login_failed.burst", status: "aberto", event_count: 5,
            window_minutes: 10, first_seen: "2026-01-01T00:00:00Z", last_seen: "2026-01-01T00:05:00Z",
            resolved_at: null, last_notification_status: "falhou_definitivo" },
        ],
        total: 1,
      }),
    },
  ]);

  render(<AlertasPage />);
  await waitFor(() => expect(screen.getByText(/falhou definitivo/i)).toBeInTheDocument());
});

test("renders no notification badge when last_notification_status is null", async () => {
  mockFetchSequence([
    {
      ok: true,
      status: 200,
      json: async () => ({
        items: [
          { id: "1", rule_name: "auth.login_failed.burst", status: "aberto", event_count: 5,
            window_minutes: 10, first_seen: "2026-01-01T00:00:00Z", last_seen: "2026-01-01T00:05:00Z",
            resolved_at: null, last_notification_status: null },
        ],
        total: 1,
      }),
    },
  ]);

  render(<AlertasPage />);
  await waitFor(() => expect(screen.getByText(/auth\.login_failed\.burst/i)).toBeInTheDocument());
  expect(screen.queryByText(/pendente|enviado|falhou/i)).not.toBeInTheDocument();
});
