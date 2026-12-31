"use client";
import { useEffect } from "react";

// Botão "Sair" e retorno ao login quando a sessão expira com a página aberta.
export default function SessionControls({ expiresAt }: { expiresAt?: number }) {
  useEffect(() => {
    if (!expiresAt) return;
    const timer = setTimeout(
      () => window.location.assign("/login"),
      Math.max(expiresAt * 1000 - Date.now(), 0)
    );
    return () => clearTimeout(timer);
  }, [expiresAt]);

  async function logout() {
    await fetch("/api/session", { method: "DELETE" });
    window.location.assign("/login");
  }

  return (
    <button
      type="button"
      onClick={logout}
      className="flex w-full items-center rounded-[0.6rem] px-3 py-2 text-[14px] font-medium text-ink-500 transition-colors hover:bg-ink-900/5 hover:text-ink-900 focus:outline-none focus:ring-2 focus:ring-accent-500/40"
    >
      Sair
    </button>
  );
}
