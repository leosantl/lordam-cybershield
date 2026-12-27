import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import MfaPage from "./page";

const pushMock = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock }),
}));

test("renders the TOTP code field", () => {
  render(<MfaPage />);
  expect(screen.getByLabelText(/c[oó]digo de autentica[cç][aã]o/i)).toBeInTheDocument();
});

// Task 65: etapa 2 do login troca o mfa_challenge_token + codigo TOTP pelo
// access_token (mfaVerify) e entao guarda a sessao em cookie httpOnly via
// POST /api/session, nunca em localStorage.
test("verifies the TOTP code and establishes the httpOnly session on success", async () => {
  sessionStorage.setItem("mfa_challenge_token", "challenge-abc");
  pushMock.mockClear();
  const fetchMock = vi.fn().mockResolvedValue({
    ok: true,
    json: async () => ({ access_token: "token-xyz", token_type: "bearer" }),
  });
  vi.stubGlobal("fetch", fetchMock);

  render(<MfaPage />);
  fireEvent.change(screen.getByLabelText(/c[oó]digo de autentica[cç][aã]o/i), {
    target: { value: "123456" },
  });
  fireEvent.click(screen.getByRole("button", { name: /verificar|confirmar|entrar/i }));

  await waitFor(() => expect(pushMock).toHaveBeenCalledWith("/"));

  const sessionCall = fetchMock.mock.calls.find(([url]) => url === "/api/session");
  expect(sessionCall).toBeTruthy();
  expect(JSON.parse(sessionCall![1].body)).toEqual({ access_token: "token-xyz" });

  vi.unstubAllGlobals();
});
