import { render, screen } from "@testing-library/react";
import LoginPage from "./page";

test("renders email and password fields", () => {
  render(<LoginPage />);
  expect(screen.getByLabelText(/email/i)).toBeInTheDocument();
  expect(screen.getByLabelText(/senha/i)).toBeInTheDocument();
});
