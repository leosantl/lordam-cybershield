import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "LORDAM CyberShield",
  description: "Plataforma de gestão de segurança cibernética LORDAM CyberShield.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="pt-BR">
      <body className="min-h-screen bg-surface-subtle font-sans text-ink-900 antialiased">
        {children}
      </body>
    </html>
  );
}
