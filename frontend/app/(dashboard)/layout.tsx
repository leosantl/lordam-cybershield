// frontend/app/(dashboard)/layout.tsx — server component: resolve o papel
// (role) a partir do cookie de sessao (lib/session.ts) e repassa para
// DashboardNav, o componente puro e testavel que de fato renderiza a
// navegacao. Fix: antes, layout.tsx tentava receber "role" como prop
// direta do Next.js, que nunca injeta props arbitrarias em layout.tsx (so
// children/params) -- "role" chegava sempre undefined, entao a navegacao
// nunca mostrava SIEM/Alertas para ninguem, mesmo um administrador
// autenticado.
import DashboardNav from "./DashboardNav";
import { getSessionExpiry, getSessionRole } from "@/lib/session";

export default async function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const role = await getSessionRole();
  const expiresAt = await getSessionExpiry();
  return (
    <DashboardNav role={role} expiresAt={expiresAt}>
      {children}
    </DashboardNav>
  );
}
