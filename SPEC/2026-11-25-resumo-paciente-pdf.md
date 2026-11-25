# Resumo do paciente em PDF (2026-11-25)

Spec da AP2. **Funcionalidade nova**: a AP1 não tem relatório por paciente. Os relatórios herdados
(`SPEC/2026-10-06-relatorios.md`, ADR-023) são gerenciais e, de propósito, não têm dados pessoais.
Regras de privacidade no ADR-030. Ordem de implementação: 3 de 4.

## O quê e por quê

A demonstração precisa mostrar o histórico clínico de um paciente fictício num documento único,
pronto para baixar e imprimir: dados cadastrais, consultas, evoluções, exames e sinais vitais de um
período identificado.

### O que a AP1 já oferece e será reutilizado

- `fpdf2==2.8.9` em `requirements.txt` (Python puro, sem dependência do sistema). **Nenhuma
  dependência nova.**
- `app/infrastructure/reports/renderers.py`: troca de caracteres fora do Latin-1 (`_pdf_text`,
  `PDF_REPLACEMENTS`), formatação de valores e aviso de dados fictícios.
- Auditoria por evento de domínio (`REPORT_EXPORTED` em `report_use_case.py`, ADR-017).
- Fontes de dados com filtro por paciente e período:
  - prontuário: `get_record`;
  - consultas: `GET /appointments?patient_id=&date_from=&date_to=`;
  - exames: `search` de laboratório com `patient_id` e período;
  - evoluções: `GET /patients/{id}/evolutions`;
  - sinais vitais: consulta por intervalo criada em `2026-11-25-evolucao-sinais-vitais.md`.

## Escopo

- Rota que gera o PDF do resumo de um paciente para um período.
- Caso de uso que reúne as seções a partir dos repositórios existentes, só lendo.
- Gerador de PDF com seções, separado do gerador de tabela única dos relatórios.
- Botão "Baixar resumo em PDF" no prontuário, com escolha do período.
- Evento de auditoria da exportação.

## Fora do escopo

- Alergias, condições, diagnósticos, prescrições e dispensações (podem entrar em spec futura).
- Assinatura digital, QR code, logotipo em imagem ou envio por e-mail.
- Fontes TrueType embutidas: continuam as fontes padrão do PDF (Latin-1), como em ADR-023.
- Alterar os relatórios gerenciais existentes ou o ADR-023.
- Alterar `static/pages/*.html`.

## Modelo de dados

Sem mudanças. Só leitura. O registro de auditoria usa a tabela de auditoria existente.

## Rota

`GET /api/v1/patients/{patient_id}/summary.pdf`

| Parâmetro | Tipo | Padrão | Regra |
|---|---|---|---|
| `date_from` | data | `date_to` − 89 dias | inclusivo |
| `date_to` | data | hoje | inclusivo |

- Resposta: `application/pdf`, `Content-Disposition: attachment;
  filename="resumo-paciente-AAAAMMDD-AAAAMMDD.pdf"` (o nome **não** leva nome nem CPF) e
  `Cache-Control: no-store`.
- Paciente inexistente → 404.
- `date_from > date_to`, ou período maior que 366 dias → 400 (`BusinessRuleViolation`).
- Data malformada → 422.

## Conteúdo do PDF

Cabeçalho da primeira página: "HealthOS — Resumo do paciente", período no formato
"01/09/2026 a 25/11/2026", "Gerado em DD/MM/AAAA HH:MM".

Rodapé de **todas** as páginas: "DADOS FICTÍCIOS — DEMONSTRAÇÃO", "Página N de M" e o aviso
didático já usado nos relatórios. O travessão é convertido por `_pdf_text`, o que é aceitável,
desde que o texto continue legível.

| Seção | Conteúdo | Regras |
|---|---|---|
| Dados cadastrais | Nome, data de nascimento, idade, sexo, CPF mascarado, convênio (só o nome) | Sem telefone, e-mail, endereço, número da carteirinha nem contatos de emergência (ADR-030) |
| Consultas | Data e hora, tipo, profissional, situação, motivo | Consultas com início no período, em ordem cronológica |
| Evoluções clínicas | Data, profissional, situação (rascunho ou assinada), texto | Evoluções do período. O texto quebra linha (`multi_cell`) |
| Exames | Exame, data da solicitação, situação. Para exames **liberados**: analito, valor, unidade, referência e classificação | Só exames liberados mostram resultado |
| Sinais vitais | Data e hora, PA, FC, temperatura, SpO₂, peso, glicemia, com unidade no cabeçalho da coluna | Medições do período |

- Cada seção vazia mostra "Sem registros no período".
- Cada seção tem limite de 200 linhas. Se o limite cortar linhas, aparece "Exibindo os 200 registros
  mais recentes do período".
- Classificações sempre em texto ("Alto", "Crítico"), nunca só por cor.

### Máscara do CPF

Função pura `mask_cpf` que aceita CPF com ou sem pontuação e mostra só os dígitos centrais. Por
exemplo, `111.444.777-35` vira `***.444.777-**`. Valor com menos de 11 dígitos vira `***`. A
máscara é aplicada no caso de uso, antes de chegar ao gerador. O CPF completo nunca entra no
documento.

## Auditoria

Novo tipo de evento `PATIENT_SUMMARY_EXPORTED = "RESUMO_PACIENTE_EXPORTADO"`, publicado a cada PDF
gerado:
- `entity_type="Paciente"` e `entity_id` com o id do paciente;
- resumo: "Resumo do paciente exportado em PDF (período DD/MM/AAAA a DD/MM/AAAA)";
- `data`: período e quantidade de linhas por seção.

O evento **não** guarda nome, CPF, nem o conteúdo das seções. Na implementação, conferir se o
manipulador de auditoria (`event_handlers.py`) grava o tipo novo sem outro ajuste.

## Tela

- Na aba "Resumo" do prontuário (`medical-record.js`), um bloco "Resumo em PDF" com:
  - campos "De" e "Até" (padrão: últimos 90 dias);
  - o botão "Baixar resumo em PDF".
- Período inválido: a mensagem aparece na tela e o download não acontece.
- Erro da API: `toast` com a mensagem.
- O download usa a mesma origem (`window.location.origin`), sem dados no armazenamento do navegador.
- Acessibilidade: campos com `label` e o botão com o texto explícito da ação.

## Critérios de aceitação

1. CA-PDF-01: a rota devolve `application/pdf` válido (começa com `%PDF-`) com o nome de arquivo
   sem dados pessoais e `Cache-Control: no-store`.
2. CA-PDF-02: sem parâmetros, o período é dos últimos 90 dias até hoje e aparece no cabeçalho.
3. CA-PDF-03: `date_from > date_to` ou mais de 366 dias devolve 400. Data malformada devolve 422.
   Paciente inexistente devolve 404.
4. CA-PDF-04: o PDF tem as cinco seções na ordem da tabela. Seções vazias dizem "Sem registros no
   período".
5. CA-PDF-05: só entram registros do período, em ordem cronológica, com limites inclusivos.
6. CA-PDF-06: o CPF aparece só mascarado. O PDF não contém o CPF completo, telefone, e-mail,
   endereço nem número da carteirinha do paciente.
7. CA-PDF-07: todas as páginas têm "DADOS FICTÍCIOS — DEMONSTRAÇÃO" (com o travessão convertido
   pelo `_pdf_text`) e "Página N de M".
8. CA-PDF-08: resultados de exame aparecem só para exames liberados, com unidade e referência.
9. CA-PDF-09: cada geração registra um evento `RESUMO_PACIENTE_EXPORTADO` com período e contagens,
   sem nome, CPF nem conteúdo clínico.
10. CA-PDF-10: nomes com acento (por exemplo, "João", "Conceição") saem corretos. Caracteres fora
    do Latin-1 são trocados sem erro.
11. CA-PDF-11: o botão do prontuário baixa o PDF com o período escolhido. Período inválido não
    chama a API.
12. CA-PDF-12: nenhuma dependência nova. Relatórios gerenciais e seus testes sem alteração.
    pytest, `npm test`, `smoke` e `a11y` sem regressão.

## Testes esperados

| Nível | Arquivo | O que verifica |
|---|---|---|
| Unidade | `tests/unit/test_patient_summary.py` (novo) | `mask_cpf` (com e sem pontuação, curto); montagem das seções, limites e estado vazio |
| Unidade | idem | gerador com compressão desligada (parâmetro do gerador, só nos testes), para procurar texto nos bytes: rodapé em todas as páginas, ausência de CPF completo e de contatos (CA-PDF-06, 07, 10) |
| Integração | `tests/integration/test_patient_summary_use_case.py` (novo) | período, ordem cronológica, exames só liberados, evento de auditoria (CA-PDF-05, 08, 09) |
| API | `tests/api/test_patient_summary_api.py` (novo) | tipo de conteúdo, cabeçalhos, 400, 404 e 422 (CA-PDF-01 a 03) |
| Frontend (jsdom) | `tests/frontend/patient-summary.test.mjs` (novo) e `package.json` | URL gerada com o período e validação (CA-PDF-11) |

Os dados dos testes são fictícios, gerados pelos fixtures e pelo seed existentes, em banco
descartável.

## Arquivos afetados

Novos:
- `app/application/services/privacy.py` (`mask_cpf`);
- `app/application/dtos/patient_summary_dto.py` (estrutura neutra das seções);
- `app/application/use_cases/patient_summary_use_case.py`;
- `app/infrastructure/reports/patient_summary_pdf.py` (reutiliza `_pdf_text` e a formatação de
  `renderers.py`).

Alterados:
- `app/domain/events.py` (tipo de evento novo);
- `app/presentation/api/v1/medical_records/router.py` (rota);
- `static/js/pages/medical-record.js` (bloco na aba "Resumo");
- testes acima, `CHANGELOG.md`, registros da AP2.

## Dependências e riscos

- Depende da consulta de sinais vitais por intervalo da spec `2026-11-25-evolucao-sinais-vitais.md`.
  Sem ela, a seção de sinais vitais usaria `page()` com período, também possível.
- Não depende da spec de retornos. Uma seção de retornos fica para depois.
- Riscos:
  - **Privacidade:** mitigada pelas regras do ADR-030 e pelos testes de ausência de dados.
  - **Caracteres:** as fontes padrão só cobrem Latin-1, e os símbolos ₂ e ≤ precisam de troca, já
    feita pelo `_pdf_text`.
  - **Desempenho:** as cinco consultas são feitas a um banco remoto no deploy. O limite de 200
    linhas por seção e o período de no máximo 366 dias contêm o custo.
  - **Demonstração pública:** a rota é aberta como as demais (ADR-002). O PDF só traz dados
    fictícios e o CPF mascarado.

## Etapas

1. Commit desta spec e do ADR-030 (com autorização).
2. Máscara, caso de uso e auditoria, com testes.
3. Gerador de PDF e rota, com testes.
4. Botão no prontuário e teste jsdom.
5. Revisão: smoke, a11y, PDF aberto e conferido visualmente, registros. Commits separados e
   autorizados.
