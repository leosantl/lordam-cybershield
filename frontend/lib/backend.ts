// frontend/lib/backend.ts — endereço do backend usado pelos proxies server-side
// (app/api/**). Em produção o container do frontend fala com o backend pela
// rede interna (API_INTERNAL_URL); o navegador usa NEXT_PUBLIC_API_URL.
export function backendUrl(path: string): string {
  return `${process.env.API_INTERNAL_URL || process.env.NEXT_PUBLIC_API_URL}${path}`;
}
