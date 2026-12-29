// Disponibiliza os tipos dos globais injetados pelo Vitest (test, expect, vi,
// describe, ...) para o verificador de tipos, já que vitest.config.ts usa
// `test.globals: true`. Sem isso, o `tsc`/`next build` não reconhece esses
// identificadores nos arquivos *.test.ts(x).
/// <reference types="vitest/globals" />
