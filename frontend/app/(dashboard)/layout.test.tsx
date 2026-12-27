import { render, screen } from "@testing-library/react";
import DashboardLayout from "./layout";

test("hides admin menu item for non-admin role", () => {
  render(<DashboardLayout role="cliente">{null}</DashboardLayout>);
  expect(screen.queryByText(/gerenciar usuarios/i)).not.toBeInTheDocument();
});

test("shows admin menu item for administrador role", () => {
  render(<DashboardLayout role="administrador">{null}</DashboardLayout>);
  expect(screen.getByText(/gerenciar usuarios/i)).toBeInTheDocument();
});
