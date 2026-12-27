import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import LoginPage from "./page";

const pushMock = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock }),
}));

test("renders email and password fields", () => {
  render(<LoginPage />);
  expect(screen.getByLabelText(/email/i)).toBeInTheDocument();
  expect(screen.getByLabelText(/senha/i)).toBeInTheDocument();
});

// Task 65: etapa 1 do login deve guardar o mfa_challenge_token (sem expor
// na URL/historico do navegador) e levar o usuario para a etapa de MFA.
test("hands off mfa_challenge_token via sessionStorage and navigates to /login/mfa on success", async () => {
  sessionStorage.clear();
  pushMock.mockClear();
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ mfa_required: true, mfa_challenge_token: "challenge-abc" }),
    })
  );

  render(<LoginPage />);
  fireEvent.change(screen.getByLabelText(/email/i), { target: { value: "a@b.com" } });
  fireEvent.change(screen.getByLabelText(/senha/i), { target: { value: "senha12345" } });
  fireEvent.click(screen.getByRole("button", { name: /entrar/i }));

  await waitFor(() => expect(pushMock).toHaveBeenCalledWith("/login/mfa"));
  expect(sessionStorage.getItem("mfa_challenge_token")).toBe("challenge-abc");

  vi.unstubAllGlobals();
});
