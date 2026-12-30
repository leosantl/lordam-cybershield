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

test("shows SIEM link for analista role but not for cliente", () => {
  const { rerender } = render(<DashboardLayout role="cliente">{null}</DashboardLayout>);
  expect(screen.queryByText(/^siem$/i)).not.toBeInTheDocument();

  rerender(<DashboardLayout role="analista">{null}</DashboardLayout>);
  expect(screen.getByText(/^siem$/i)).toBeInTheDocument();
});

test("shows Alertas link for analista role but not for cliente", () => {
  const { rerender } = render(<DashboardLayout role="cliente">{null}</DashboardLayout>);
  expect(screen.queryByText(/^alertas$/i)).not.toBeInTheDocument();

  rerender(<DashboardLayout role="analista">{null}</DashboardLayout>);
  expect(screen.getByText(/^alertas$/i)).toBeInTheDocument();
});

test('shows "Visão geral" link pointing to "/" for every role, including cliente', () => {
  const { rerender } = render(<DashboardLayout role="cliente">{null}</DashboardLayout>);
  expect(screen.getByRole("link", { name: /vis[ãa]o geral/i })).toHaveAttribute("href", "/");

  rerender(<DashboardLayout role="administrador">{null}</DashboardLayout>);
  expect(screen.getByRole("link", { name: /vis[ãa]o geral/i })).toHaveAttribute("href", "/");
});

test('shows "Visão geral" link even without a role prop', () => {
  render(<DashboardLayout>{null}</DashboardLayout>);
  expect(screen.getByRole("link", { name: /vis[ãa]o geral/i })).toBeInTheDocument();
});
