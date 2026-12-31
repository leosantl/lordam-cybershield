import type { Config } from "tailwindcss";

// Design tokens para LORDAM CyberShield -- linguagem visual inspirada no
// macOS/iOS/apple.com: cinza neutro quase-preto para texto (nunca slate
// azulado), fundo de pagina no cinza caracteristico da Apple (#f5f5f7),
// cards separados por sombra suave em vez de borda dura, accent no
// systemBlue da Apple, e as cores semanticas do sistema (systemGreen/
// systemOrange/systemRed) para os badges de status que ja existiam.
const config: Config = {
  content: ["./app/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: {
          50: "#fbfbfd",
          100: "#f5f5f7",
          200: "#e8e8ed",
          300: "#d2d2d7",
          400: "#aeaeb2",
          500: "#86868b",
          600: "#6e6e73",
          700: "#515154",
          800: "#2c2c2e",
          900: "#1d1d1f",
          950: "#0a0a0b",
        },
        surface: {
          DEFAULT: "#ffffff",
          subtle: "#f5f5f7",
          muted: "#f0f0f2",
          border: "#e8e8ed",
        },
        // systemBlue da Apple (claro/escuro da documentacao de HIG), nao o
        // azul generico de frameworks web.
        accent: {
          50: "#eef6ff",
          100: "#d9ecff",
          400: "#0a84ff",
          500: "#007aff",
          600: "#0066cc",
          700: "#0058ad",
        },
        // systemRed -- mesma estrutura de `accent`, usado para erro de
        // validacao/requisicao (login/MFA) e para o badge "aberto"/"falhou".
        danger: {
          50: "#fff1f0",
          100: "#ffe1de",
          400: "#ff6961",
          500: "#ff3b30",
          600: "#d70015",
          700: "#a8000f",
        },
        // systemGreen -- usado para o badge "enviado"/estado de sucesso.
        success: {
          50: "#eefbf1",
          100: "#d8f5e0",
          400: "#30d158",
          500: "#34c759",
          600: "#248a3d",
          700: "#1b6b2f",
        },
        // systemOrange -- usado para o badge "pendente"/estado de alerta.
        warning: {
          50: "#fff6ea",
          100: "#ffe9c7",
          400: "#ff9f0a",
          500: "#ff9500",
          600: "#c93400",
          700: "#9c2a00",
        },
      },
      fontFamily: {
        sans: [
          "var(--font-sans)",
          "-apple-system",
          "BlinkMacSystemFont",
          "system-ui",
          "Segoe UI",
          "Roboto",
          "sans-serif",
        ],
      },
      fontSize: {
        xs: ["0.75rem", { lineHeight: "1rem" }],
        sm: ["0.875rem", { lineHeight: "1.25rem" }],
        base: ["1rem", { lineHeight: "1.5rem" }],
        lg: ["1.125rem", { lineHeight: "1.75rem" }],
        xl: ["1.25rem", { lineHeight: "1.75rem" }],
        "2xl": ["1.5rem", { lineHeight: "2rem" }],
        "3xl": ["1.875rem", { lineHeight: "2.25rem" }],
        "4xl": ["2.25rem", { lineHeight: "2.5rem", letterSpacing: "-0.02em" }],
      },
      boxShadow: {
        // Sombra suave e difusa usada nos cards no lugar de borda dura --
        // mesmo principio visual do macOS (separacao por profundidade, nao
        // por linha).
        card: "0 1px 2px rgba(0,0,0,0.04), 0 8px 24px -8px rgba(0,0,0,0.08)",
        "card-hover": "0 1px 2px rgba(0,0,0,0.04), 0 16px 32px -12px rgba(0,0,0,0.12)",
      },
    },
  },
  plugins: [],
};

export default config;
