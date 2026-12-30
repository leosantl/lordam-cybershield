import { render, screen, fireEvent, waitFor, within } from "@testing-library/react";
import SiemPage from "./page";

function mockFetchOnce(response: { ok: boolean; status: number; json: () => Promise<unknown> }) {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));
}

afterEach(() => {
  vi.unstubAllGlobals();
});

test("renders all filter fields", () => {
  render(<SiemPage />);
  expect(screen.getByLabelText(/tipo de evento/i)).toBeInTheDocument();
  expect(screen.getByLabelText(/busca livre/i)).toBeInTheDocument();
  expect(screen.getByLabelText(/data inicial/i)).toBeInTheDocument();
  expect(screen.getByLabelText(/data final/i)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: /buscar/i })).toBeInTheDocument();
});

test("renders filter fields and loads events on submit", async () => {
  mockFetchOnce({
    ok: true,
    status: 200,
    json: async () => ({
      items: [
        {
          id: "1",
          source: "security",
          event_type: "auth.login_failed",
          created_at: "2026-01-01T00:00:00Z",
          detail: null,
        },
      ],
      total: 1,
    }),
  });

  render(<SiemPage />);
  expect(screen.getByLabelText(/tipo de evento/i)).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: /buscar/i }));

  await waitFor(() => expect(screen.getByText(/auth\.login_failed/i)).toBeInTheDocument());
});

test("sends date range, event type and free-text filters as query params", async () => {
  const fetchMock = vi.fn().mockResolvedValue({
    ok: true,
    status: 200,
    json: async () => ({ items: [], total: 0 }),
  });
  vi.stubGlobal("fetch", fetchMock);

  render(<SiemPage />);
  fireEvent.change(screen.getByLabelText(/data inicial/i), { target: { value: "2026-01-01" } });
  fireEvent.change(screen.getByLabelText(/data final/i), { target: { value: "2026-01-31" } });
  fireEvent.change(screen.getByLabelText(/tipo de evento/i), { target: { value: "auth.login_failed" } });
  fireEvent.change(screen.getByLabelText(/busca livre/i), { target: { value: "192.168" } });
  fireEvent.click(screen.getByRole("button", { name: /buscar/i }));

  await waitFor(() => expect(fetchMock).toHaveBeenCalled());
  const [calledUrl] = fetchMock.mock.calls[0];
  expect(calledUrl).toContain("from=2026-01-01");
  expect(calledUrl).toContain("to=2026-01-31");
  expect(calledUrl).toContain("event_type=auth.login_failed");
  expect(calledUrl).toContain("q=192.168");
  expect(calledUrl).toContain("offset=0");
});

test("shows a clear message when the search is unavailable (503)", async () => {
  mockFetchOnce({ ok: false, status: 503, json: async () => ({}) });

  render(<SiemPage />);
  fireEvent.click(screen.getByRole("button", { name: /buscar/i }));

  await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent(/indispon[íi]vel/i));
});

test("shows a generic error message for other failures, without claiming unavailability", async () => {
  mockFetchOnce({ ok: false, status: 500, json: async () => ({}) });

  render(<SiemPage />);
  fireEvent.click(screen.getByRole("button", { name: /buscar/i }));

  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent(/n[ãa]o foi poss[íi]vel/i);
  expect(alert).not.toHaveTextContent(/indispon[íi]vel/i);
});

test("shows an empty-state message when the search returns no events", async () => {
  mockFetchOnce({ ok: true, status: 200, json: async () => ({ items: [], total: 0 }) });

  render(<SiemPage />);
  fireEvent.click(screen.getByRole("button", { name: /buscar/i }));

  await waitFor(() => expect(screen.getByText(/nenhum evento encontrado/i)).toBeInTheDocument());
});

test("paginates with next/previous controls using limit/offset", async () => {
  const items = Array.from({ length: 20 }, (_, i) => ({
    id: String(i),
    source: "audit",
    event_type: "user.created",
    created_at: "2026-01-01T00:00:00Z",
    detail: null,
  }));
  const fetchMock = vi.fn().mockResolvedValue({
    ok: true,
    status: 200,
    json: async () => ({ items, total: 45 }),
  });
  vi.stubGlobal("fetch", fetchMock);

  render(<SiemPage />);
  fireEvent.click(screen.getByRole("button", { name: /buscar/i }));
  await waitFor(() => expect(screen.getAllByText(/user\.created/i).length).toBeGreaterThan(0));

  const prevButton = screen.getByRole("button", { name: /anterior/i });
  const nextButton = screen.getByRole("button", { name: /pr[óo]xima/i });
  expect(prevButton).toBeDisabled();
  expect(nextButton).not.toBeDisabled();

  fireEvent.click(nextButton);
  await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
  const [secondCallUrl] = fetchMock.mock.calls[1];
  expect(secondCallUrl).toContain("offset=20");
});

test("renders event source and date in the results table", async () => {
  mockFetchOnce({
    ok: true,
    status: 200,
    json: async () => ({
      items: [
        {
          id: "1",
          source: "audit",
          event_type: "user.created",
          created_at: "2026-01-01T12:00:00Z",
          detail: { foo: "bar" },
        },
      ],
      total: 1,
    }),
  });

  render(<SiemPage />);
  fireEvent.click(screen.getByRole("button", { name: /buscar/i }));

  const row = await screen.findByRole("row", { name: /user\.created/i });
  expect(within(row).getByText(/auditoria/i)).toBeInTheDocument();
});
