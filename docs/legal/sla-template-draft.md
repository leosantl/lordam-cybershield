# Rascunho de Acordo de Nível de Serviço (SLA) — NÃO VINCULANTE

> **AVISO IMPORTANTE, LEIA ANTES DE USAR ESTE DOCUMENTO**
>
> Este é um **rascunho de ponto de partida**, gerado por uma sessão de
> programação (Claude Code), não por um advogado. Ele **não é um contrato
> válido**, não foi revisado por nenhum profissional jurídico, e não deve ser
> enviado a nenhum cliente real nesta forma. Toda cláusula entre colchetes
> `[ASSIM]` é um espaço reservado que precisa de uma decisão de negócio e/ou
> jurídica antes de qualquer uso. Claude não presta consultoria jurídica.
> Consulte um advogado especializado em contratos de tecnologia/SaaS e em
> legislação de proteção de dados aplicável (ex.: LGPD, se operando no
> Brasil) antes de usar qualquer versão deste documento com um cliente.
>
> **Em particular**, nenhum número de disponibilidade (uptime), tempo de
> resposta ou crédito de serviço foi preenchido abaixo. A infraestrutura
> atual deste sistema (ver `infra/docker-compose.yml`) roda em **instância
> única** — um banco de dados, uma instância do backend — **sem redundância
> nem failover automático**. Prometer uma porcentagem de disponibilidade
> (como "99,9%") sem uma arquitetura de alta disponibilidade por trás seria
> uma promessa que a infraestrutura atual não sustenta. Esse número só deve
> ser preenchido depois que a arquitetura de implantação real (redundância,
> monitoramento externo, plano de resposta a incidentes) estiver definida e
> puder, de fato, sustentar o compromisso assumido.

---

## 1. Partes

**Contratada:** [NOME DA EMPRESA], [CNPJ/identificação legal].
**Contratante:** [NOME DO CLIENTE].

## 2. Objeto

Prestação do serviço [NOME DO PRODUTO/PLATAFORMA], consistindo em
monitoramento de segurança (SIEM), detecção de eventos de segurança,
alertas e [DESCREVER O ESCOPO REAL CONTRATADO — ex.: "monitoramento
passivo com alertas automatizados", "resposta automatizada a um conjunto
definido de incidentes" — **não** descrever o serviço como incluindo SOC
24/7, SOAR completo, EDR/XDR ou qualquer outra capacidade que o sistema
não tenha de fato, sob risco de descumprimento contratual por publicidade
enganosa].

## 3. Disponibilidade do serviço (Uptime)

[PLACEHOLDER — preencher somente após definição real da arquitetura de
implantação (redundância, monitoramento de terceiros, plano de DR). Sem
isso, não preencher com nenhum número.]

Janela de manutenção programada: [A DEFINIR].

## 4. Tempo de resposta a incidentes

| Severidade | Critério | Tempo de primeira resposta | Tempo-alvo de resolução |
|---|---|---|---|
| Crítica | [ex.: indisponibilidade total, vazamento confirmado de dados] | [A DEFINIR — depende de quem efetivamente monitora o sistema fora do horário comercial; hoje não há equipe de plantão 24/7] | [A DEFINIR] |
| Alta | [ex.: degradação significativa, alerta de segurança não tratado] | [A DEFINIR] | [A DEFINIR] |
| Média/Baixa | [ex.: bug sem impacto de segurança] | [A DEFINIR] | [A DEFINIR] |

> Nota: preencher esta tabela com compromissos reais, não aspiracionais.
> Um SLA de "resposta em 15 minutos, 24/7" só é verdadeiro se existir, de
> fato, alguém de plantão nesse horário.

## 5. Canal e horário de suporte

[A DEFINIR — ex.: e-mail em horário comercial, horário local, fuso
horário].

## 6. Compromissos de segurança (o que o sistema de fato faz hoje)

Esta seção pode, com segurança, referenciar apenas o que está implementado
e verificado — ver `docs/compliance/gap-analysis-soc2-iso27001.md` para o
levantamento completo:

- Autenticação multifator obrigatória para todos os usuários.
- Isolamento de dados entre clientes (tenants) por controle de acesso em
  nível de linha no banco de dados, testado automaticamente.
- Trilha de auditoria imutável (cadeia de hash) para ações administrativas.
- Varredura automatizada de vulnerabilidades e segredos vazados antes de
  cada implantação de código.
- Resposta automatizada a um conjunto definido de padrões de abuso (ver
  seção de SOAR do gap-analysis).

**Não incluir nesta seção** (porque ainda não existem): certificação
SOC 2 ou ISO 27001, monitoramento humano 24/7, EDR/XDR, SOC completo,
correlação avançada/ML de ameaças — a menos que isso mude e possa ser
comprovado.

## 7. Créditos de serviço por descumprimento

[A DEFINIR — fórmula de crédito proporcional ao tempo de indisponibilidade
acima do compromissado na Seção 3. Sem compromisso de uptime definido,
esta seção não pode ser preenchida ainda.]

## 8. Proteção de dados

[PLACEHOLDER — cláusulas de tratamento de dados pessoais, base legal,
retenção, direitos do titular, notificação de incidente de dados. Exige
revisão por advogado com conhecimento da legislação aplicável (LGPD e/ou
outras, conforme jurisdição das partes).]

## 9. Limitação de responsabilidade

[PLACEHOLDER — cláusula padrão de limitação de responsabilidade. Exige
redação jurídica; não usar um valor ou escopo de limitação sem revisão de
advogado, especialmente dado que o serviço lida com dados de segurança de
terceiros.]

## 10. Vigência, renovação e rescisão

[A DEFINIR.]

## 11. Legislação aplicável e foro

[A DEFINIR, conforme jurisdição das partes.]

---

*Documento gerado como rascunho de trabalho em [DATA]. Toda seção marcada
como `[A DEFINIR]` ou `[PLACEHOLDER]` precisa de decisão de negócio e
revisão jurídica antes de qualquer uso com cliente real.*
