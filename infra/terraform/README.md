# Terraform (esqueleto neutro quanto a provedor)

Este diretório contém apenas o **esqueleto** do Terraform para a Fase 1: a
versão mínima exigida do Terraform (`>= 1.7`) e a variável `environment`,
sem nenhum provedor (AWS/GCP/Azure) ou módulo de infraestrutura real
amarrado ao código.

## Decisão de provedor pendente

A escolha do provedor de nuvem **não foi definida** nesta fase. Isso não é
uma lacuna nova: é um risco já registrado na seção "Premissas, riscos,
custos e dependências externas (seção 20)" do plano de implementação
(`docs/plans/2026-12-26-fase1-fundacao-segura.md`, tabela de riscos, item
"Provedor de nuvem"):

- **Decisão/Premissa:** não definida pelo usuário; o Terraform desta fase é
  um esqueleto neutro (sem provider amarrado), documentando apenas
  variáveis.
- **Risco:** retrabalho ao escolher o provedor real.
- **Mitigação:** a decisão de infraestrutura fica para quando houver um
  ambiente de produção real; não é bloqueante para a Fase 1, que roda 100%
  localmente via Docker Compose.

Módulos de provedor real (AWS/GCP/Azure) ficam fora do escopo de código da
Fase 1 e devem ser adicionados somente quando essa decisão for tomada.
