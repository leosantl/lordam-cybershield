import { render, screen } from "@testing-library/react";
import DashboardNav from "./DashboardNav";

// Renomeado de layout.test.tsx: a navegacao em si foi extraida para este
// componente puro (DashboardNav) porque layout.tsx virou um server
// component que resolve "role" sozinho (via lib/session.ts) e nao recebe
// mais prop nenhuma do Next.js -- ver comentario em layout.tsx.
//
// Os testes de "gerenciar usuarios" foram removidos: esse link apontava
// para /users, uma pagina que nunca existiu no frontend (link morto desde
// sempre). O fix de roteamento desta mudanca tambem removeu os outros
// links mortos (/audit, /health) do componente.

test("always shows the Visão geral link, regardless of role", () => {
  const { unmount, rerender } = render(<DashboardNav>{null}</DashboardNav>);
  expect(screen.getByText(/^visão geral$/i)).toBeInTheDocument();

  rerender(<DashboardNav role="cliente">{null}</DashboardNav>);
  expect(screen.getByText(/^visão geral$/i)).toBeInTheDocument();
  unmount();
});

test("hides SIEM/Alertas links for cliente role", () => {
  render(<DashboardNav role="cliente">{null}</DashboardNav>);
  expect(screen.queryByText(/^siem$/i)).not.toBeInTheDocument();
  expect(screen.queryByText(/^alertas$/i)).not.toBeInTheDocument();
});

test("hides SIEM/Alertas links when role is undefined", () => {
  render(<DashboardNav>{null}</DashboardNav>);
  expect(screen.queryByText(/^siem$/i)).not.toBeInTheDocument();
  expect(screen.queryByText(/^alertas$/i)).not.toBeInTheDocument();
});

test("shows SIEM link for analista role but not for cliente", () => {
  const { rerender } = render(<DashboardNav role="cliente">{null}</DashboardNav>);
  expect(screen.queryByText(/^siem$/i)).not.toBeInTheDocument();

  rerender(<DashboardNav role="analista">{null}</DashboardNav>);
  expect(screen.getByText(/^siem$/i)).toBeInTheDocument();
});

test("shows Alertas link for analista role but not for cliente", () => {
  const { rerender } = render(<DashboardNav role="cliente">{null}</DashboardNav>);
  expect(screen.queryByText(/^alertas$/i)).not.toBeInTheDocument();

  rerender(<DashboardNav role="analista">{null}</DashboardNav>);
  expect(screen.getByText(/^alertas$/i)).toBeInTheDocument();
});

test("shows SIEM and Alertas links for administrador role", () => {
  render(<DashboardNav role="administrador">{null}</DashboardNav>);
  expect(screen.getByText(/^siem$/i)).toBeInTheDocument();
  expect(screen.getByText(/^alertas$/i)).toBeInTheDocument();
});

test("hides Usuários/Chaves de API links for analista and cliente roles", () => {
  const { rerender } = render(<DashboardNav role="cliente">{null}</DashboardNav>);
  expect(screen.queryByText(/^usuários$/i)).not.toBeInTheDocument();
  expect(screen.queryByText(/^chaves de api$/i)).not.toBeInTheDocument();

  rerender(<DashboardNav role="analista">{null}</DashboardNav>);
  expect(screen.queryByText(/^usuários$/i)).not.toBeInTheDocument();
  expect(screen.queryByText(/^chaves de api$/i)).not.toBeInTheDocument();
});

test("shows Usuários and Chaves de API links for administrador role", () => {
  render(<DashboardNav role="administrador">{null}</DashboardNav>);
  expect(screen.getByText(/^usuários$/i)).toBeInTheDocument();
  expect(screen.getByText(/^chaves de api$/i)).toBeInTheDocument();
});
