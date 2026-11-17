# Redesign visual do HealthOS (2026-11-17)

Primeira spec de evolução da AP2. Decisões registradas no ADR-029 (`docs/DECISOES.md`).

## O quê e por quê

### Contexto e motivação

O frontend herdado da AP1 (ADR-004: HTML com módulos ES, sem etapa de build, Tailwind Play CDN e um
único `static/css/app.css`) funciona e passou nos testes de acessibilidade da AP1, mas tem
identidade visual genérica:

- o logotipo da barra de navegação é um ícone do Font Awesome (`fa-hospital-user`) num quadrado
  azul, seguido do texto "Health<span>OS</span>" (`static/js/core/layout.js`);
- o favicon (`static/favicon.svg`) é um quadrado azul com cruz branca, sem relação com o logotipo;
- o portal (`index.html`) abre direto num título e em abas, sem apresentação do sistema;
- todos os cartões usam a mesma classe global `.glass-card` (67 ocorrências em 27 arquivos de
  `index.html` e `static/`), com fundo translúcido e pouca hierarquia entre ações principais e
  secundárias.

A equipe da AP2 quer uma identidade moderna, elegante e tecnológica, mantendo o nome HealthOS, a
arquitetura e todo o comportamento existente.

### Objetivos

1. Dar ao HealthOS identidade visual própria: símbolo em SVG, paleta definida e tipografia
   consistente.
2. Apresentar o sistema no portal com um banner (hero) com imagem hospitalar.
3. Melhorar a hierarquia visual do portal (abas de visão, cartões de ação, modais).
4. Manter ou melhorar a conformidade WCAG 2.2 AA em todas as larguras testadas.
5. Não alterar APIs, rotas, regras de negócio nem a arquitetura em camadas.

## Escopo

- Novas classes CSS próprias do redesign, com prefixo `hos-`, em `static/css/app.css`, que já é
  carregado pelo portal e pelas 14 páginas internas. Não se cria arquivo CSS adicional, e
  `static/pages/*.html` não é alterado.
- Variáveis CSS (custom properties) com a paleta, em `:root`.
- Símbolo do HealthOS em SVG inline na barra de navegação (`layout.js`) e favicon redesenhado
  (`static/favicon.svg`) com o mesmo símbolo.
- Banner hero no topo do portal (`index.html`), com imagem hospitalar em `static/img/`.
- Reestilização do portal: cabeçalho, abas de visão, cartões e modais.
- Reestilização da barra de navegação e do aviso de demonstração, aplicada às 15 páginas porque
  ambos são gerados por `layout.js`.
- Ajustes de responsividade e acessibilidade decorrentes das mudanças acima.

## Fora do escopo

- Backend: `main.py`, `app/`, `config/`, modelos, rotas, esquemas e dados.
- Banco de dados, seed, migrações e o `app.db` versionado.
- Novas funcionalidades, telas, rotas ou textos de regra de negócio.
- Alterar a classe global `.glass-card` ou removê-la das páginas que não forem reestilizadas.
- Introduzir etapa de build, framework de UI, configuração do Tailwind ou novas dependências npm
  ou Python.
- Modo escuro.
- Reestilizar o conteúdo interno das 14 páginas de `static/pages/` além da navegação e do aviso de
  demonstração compartilhados; isso exige spec própria.
- Troca do nome HealthOS ou criação de marca nova.

## Modelo de dados (resumo)

Sem mudanças.

## Rotas

Sem mudanças. O banner usa um arquivo estático novo em `static/img/`, servido pela montagem de
arquivos estáticos já existente.

## Identidade visual e paleta

Identidade moderna, elegante e tecnológica, sobre fundos claros. Valores propostos; a razão de
contraste de cada combinação usada em texto é conferida na implementação (axe e cálculo manual),
e um valor pode ser ajustado para atingir AA sem mudar a família de cor.

| Token (`--hos-*`) | Uso | Valor proposto |
|---|---|---|
| `--hos-blue-900` | Azul profundo: títulos, barra de navegação, fundo do hero | `#0B2545` |
| `--hos-blue-700` | Azul médio: botões primários, aba ativa, links | `#1D4ED8` |
| `--hos-teal-700` | Teal escuro: texto e ícones de destaque | `#0F766E` |
| `--hos-teal-200` | Teal claro: fundos, bordas, detalhes decorativos | `#99F6E4` |
| `--hos-teal-50` | Teal muito claro: fundo de seções e realces | `#F0FDFA` |
| `--hos-surface` | Superfície de cartões e modais | `#FFFFFF` |
| `--hos-bg` | Fundo da página | `#F8FAFC` |
| `--hos-text` | Texto principal | `#0F172A` |
| `--hos-text-muted` | Texto secundário | `#475569` |

Regras de cor:

- Teal claro (`--hos-teal-200`, `--hos-teal-50`) só em fundos, bordas e detalhes; nunca como cor de
  texto ou de ícone informativo sobre fundo claro.
- Texto sobre fundo claro: contraste mínimo de 4,5:1 (texto normal) e 3:1 (texto grande, a partir
  de 24 px, ou 18,66 px em negrito).
- Componentes de interface e indicador de foco: contraste mínimo de 3:1 com o fundo adjacente.
- Cor nunca é o único meio de transmitir estado (aba ativa, alerta, erro).
- Os tokens de visualização (`--viz-*`) e as classes `.flag-*` e `.meter-*` existentes não mudam.
- Tipografia: Inter (já carregada), sem nova fonte.

## Logotipo

- Símbolo próprio criado pela equipe em SVG, sem uso de marca de terceiros nem de ícone de
  biblioteca.
- Inserido inline na barra de navegação, com `aria-hidden="true"`; o nome acessível do link
  continua sendo o texto "HealthOS". O teste `tests/frontend/navigation.test.mjs` exige que
  `#app-nav` não contenha `img`, por isso o logotipo não pode ser `<img>`.
- Legível a partir de 24 px de altura; usa no máximo três cores da paleta.
- `static/favicon.svg` passa a usar o mesmo símbolo.
- A marcação textual "Health" + "OS" é mantida.

## Banner (hero)

- Ocupa o topo do portal (`index.html`), acima do cabeçalho com `#page-title` e `#page-subtitle`,
  que continuam existindo e continuam sendo atualizados por `switchView`.
- Imagem hospitalar (ambiente, equipamento ou equipe), sem pacientes reais identificáveis.
- Origem e licença compatíveis com uso acadêmico e redistribuição no repositório: imagem própria
  ou de banco com licença livre. Fonte, autor e licença são registrados em
  `static/img/CREDITOS.md`.
- Formato WebP, até 200 KB, com dimensões definidas no HTML (`width`/`height`) para evitar
  deslocamento do layout.
- Imagem decorativa (`alt=""`) quando o texto do banner já transmite a informação; caso contrário,
  `alt` descritivo.
- Texto do banner sobre sobreposição do azul profundo, com contraste AA medido no ponto mais claro
  da imagem.
- Em telas estreitas a imagem pode ser recortada ou substituída por fundo sólido, sem esconder o
  texto.
- O banner não traz chamada para ação nova; no máximo leva às abas de visão já existentes.

## Organização do portal

De cima para baixo:

1. Barra de navegação (`layout.js`) com o novo logotipo.
2. Aviso de demonstração, mantido e visível, com o novo estilo.
3. Banner hero.
4. Cabeçalho com `#page-title` e `#page-subtitle`.
5. Abas de visão `btn-view-patient`, `btn-view-doctor`, `btn-view-nursing` e
   `btn-view-psychology`, mesma ordem e mesmos rótulos.
6. Grades `grid-patient`, `grid-doctor`, `grid-nursing` e `grid-psychology`, com cartões nas
   novas classes `hos-*`.
7. Modais existentes (`modal-cadastro`, `modal-consultas`, `modal-agenda`, `modal-fatura`,
   `modal-doc-history`, `modal-doc-new`, `modal-doc-alerts`), reestilizados sem mudar o conteúdo
   nem o comportamento.

Nenhum cartão, campo, botão ou modal é removido, renomeado ou reordenado de forma que altere o
fluxo.

## Preservação de IDs e JavaScript

- IDs mantidos: `page-title`, `page-subtitle`, `btn-view-*`, `grid-*`, `app-nav`, IDs de modais,
  formulários e campos usados por `static/js/` (por exemplo `p-slot-id`, `d-note-doctor`, `board`).
- Atributos `data-*` mantidos com os mesmos nomes e valores (`data-view`, `data-action`,
  `data-portal-patient` e demais usados pelos scripts e pelos testes).
- A lógica JavaScript não muda. A única alteração admitida em `static/js/pages/portal.js` são as
  constantes de classe `ACTIVE_TAB` e `INACTIVE_TAB`, que passam a conter as classes novas; em
  `static/js/core/layout.js`, só a marcação do logotipo, as classes da barra e do aviso de
  demonstração.
- A altura reservada para a barra é fixa em 73 px nesta spec (`h-[73px]`, repetida no portal e
  nas 14 páginas internas). O novo logotipo e a barra cabem nesse espaço; a reserva não é alterada
  em nenhuma página, nem individualmente nem em conjunto.
- Antes de cada commit de implementação, uma busca confirma que cada ID e `data-*` usado em
  `static/js/` e em `tests/frontend/` continua presente no HTML.

## Responsividade

- Larguras de referência: 1440, 1024, 768, 390, 375 e 360 px, as mesmas de
  `tests/frontend/a11y.review.mjs`.
- Sem rolagem horizontal da página em nenhuma largura.
- Abas de visão: em uma linha a partir de 768 px; abaixo, quebram em duas linhas ou rolam dentro do
  próprio contêiner, sem cortar rótulos.
- Cartões: uma coluna abaixo de 640 px e duas a partir daí, como hoje.
- Banner: altura reduzida em telas estreitas, texto legível sem zoom.
- Alvos de toque com pelo menos 24 × 24 px (WCAG 2.5.8), buscando 44 × 44 px nos botões
  principais.
- O comportamento existente da navegação (barra completa a partir de 1024 px e menu móvel abaixo,
  ADR-027) é preservado.

## Acessibilidade

- WCAG 2.2 nível AA.
- Linha de base: antes de qualquer alteração visual, as violações do `npm run a11y` (axe com tags
  WCAG 2.2 AA nas seis larguras) são registradas por regra, página, largura e elemento.
- Após o redesign não pode haver violação nova em relação à linha de base.
- Violações herdadas nos elementos dentro do escopo (portal, barra de navegação e aviso de
  demonstração) são corrigidas. A que não puder ser corrigida sem sair do escopo é documentada no
  registro da sessão, com regra, local e motivo.
- Violações herdadas fora do escopo (conteúdo interno de `static/pages/`) não são corrigidas
  nesta spec; ficam documentadas para spec futura.
- Contrastes conforme as regras de cor acima.
- Foco visível em todos os elementos interativos, com indicador de pelo menos 3:1 (o estilo atual
  de `focus-visible` pode mudar de cor, mas não ser removido).
- Ordem de tabulação igual à ordem visual.
- Aba ativa continua indicada por `aria-pressed`, já definido por `switchView` em `portal.js`, e
  visualmente por algo além da cor (peso, borda ou marcador).
- Imagens decorativas com `alt=""` e SVG decorativo com `aria-hidden="true"`.
- Animações e transições respeitam `prefers-reduced-motion`.
- Zoom de 200% sem perda de conteúdo ou função.

## Critérios de aceitação

1. CA-RV-01: a barra de navegação de todas as páginas exibe o símbolo SVG inline do HealthOS e o
   texto "HealthOS"; `#app-nav` não contém `img`.
2. CA-RV-02: `static/favicon.svg` usa o mesmo símbolo do logotipo.
3. CA-RV-03: o portal exibe o banner hero com imagem hospitalar em WebP de até 200 KB, com
   créditos e licença registrados em `static/img/CREDITOS.md`.
4. CA-RV-04: a paleta está definida como custom properties `--hos-*` em `:root`, e as classes
   novas do redesign usam o prefixo `hos-`.
5. CA-RV-05: a regra `.glass-card` em `app.css` está igual à de `ap1-base`.
6. CA-RV-06: nenhum texto usa teal claro (`--hos-teal-200`, `--hos-teal-50`) como cor; toda
   combinação de texto e fundo nova atinge 4,5:1 (ou 3:1 para texto grande), com tabela de
   contrastes no registro da sessão.
7. CA-RV-07: todos os IDs e atributos `data-*` referenciados em `static/js/` e `tests/frontend/`
   existem no HTML, com os mesmos valores.
8. CA-RV-08: trocar de visão no portal atualiza `#page-title`, `#page-subtitle`, a aba ativa e a
   grade visível, como antes.
9. CA-RV-09: as alterações ficam restritas ao escopo aprovado. A referência das comparações é o
   commit que registra esta spec e o ADR-029 na branch `feature/redesign-visual` (commit da spec),
   com hash anotado no registro da sessão de implementação. Como as comparações começam depois
   desse commit, a própria spec e o ADR-029 aprovados não aparecem como alteração.
   - Implementação: somente os arquivos enumerados abaixo. Nenhum diretório é permitido por
     inteiro.
     - `index.html`;
     - `static/css/app.css`;
     - `static/js/core/layout.js`;
     - `static/js/pages/portal.js`;
     - `static/favicon.svg`;
     - `static/img/hero-healthos.webp` (imagem do banner);
     - `static/img/CREDITOS.md` (fonte, autor e licença da imagem).
   - Testes, por exceção: arquivos `*.mjs` diretamente em `tests/frontend/`, criados ou ajustados
     como teste de regressão diretamente necessário para verificar um critério de aceitação desta
     spec. Cada arquivo é registrado na sessão com o critério que o justifica. A exceção não
     autoriza refatoração nem alterações gerais na suíte.
   - Documentação da AP2: `SPEC/2026-11-17-redesign-visual.md`, `docs/DECISOES.md`,
     `CHANGELOG.md`, `prompts/sessoes/` e `diario/` podem ser atualizados conforme necessário,
     seguindo o `AGENTS.md`.
   - Verificação de commits: o comando abaixo exclui somente os caminhos dos três grupos e deve
     retornar vazio. Qualquer arquivo listado, alterado, criado ou removido, está fora do escopo e
     reprova o critério.

     ```bash
     git diff --name-only <commit-da-spec>..HEAD -- . \
       ':(exclude)index.html' \
       ':(exclude)static/css/app.css' \
       ':(exclude)static/js/core/layout.js' \
       ':(exclude)static/js/pages/portal.js' \
       ':(exclude)static/favicon.svg' \
       ':(exclude)static/img/hero-healthos.webp' \
       ':(exclude)static/img/CREDITOS.md' \
       ':(exclude,glob)tests/frontend/*.mjs' \
       ':(exclude)SPEC/2026-11-17-redesign-visual.md' \
       ':(exclude)docs/DECISOES.md' \
       ':(exclude)CHANGELOG.md' \
       ':(exclude)prompts/sessoes/' \
       ':(exclude)diario/'
     ```

     Assim aparecem, se alterados, `static/pages/*.html`, os demais arquivos de `static/js/`,
     `static/css/` e `static/img/`, o backend (`main.py`, `app/`), `config/`, o banco de dados
     (`app.db`), o seed, migrações (o projeto não tem; nenhuma é criada), os testes Python,
     `requirements*.txt`, `tests/frontend/package*.json` e qualquer `*.mjs` em subpasta de
     `tests/frontend/`. A forma `glob` restringe a exceção dos testes aos arquivos diretamente na
     pasta.
   - Verificação da árvore de trabalho: a comparação entre commits não mostra arquivos não
     rastreados nem alterações ainda sem commit. Por isso, a conferência inclui também
     `git status --short --untracked-files=all`. A opção `--untracked-files=all` lista cada
     arquivo de uma pasta nova (por exemplo, `static/img/`) em vez de só a pasta. Toda linha
     exibida (`??`, `A`, `M`, `D` ou `R`) precisa estar num dos três grupos; qualquer outra reprova
     o critério.
   - Para o registro da sessão, são anotadas as saídas de
     `git diff --name-status <commit-da-spec>..HEAD` e de
     `git status --short --untracked-files=all`. Ambas são conferidas grupo a grupo, incluindo a
     justificativa de cada `*.mjs`.
10. CA-RV-10: nenhuma dependência nova em `requirements*.txt` ou `tests/frontend/package.json`.
11. CA-RV-11: sem rolagem horizontal nas seis larguras de referência.
12. CA-RV-12: as violações do `npm run a11y` na linha de base estão registradas; após o redesign
    não há violação nova; as herdadas no portal, na barra de navegação e no aviso de demonstração
    foram corrigidas ou, quando impossível dentro do escopo, documentadas com motivo; as herdadas
    fora do escopo estão documentadas.
13. CA-RV-13: `npm test`, `npm run smoke`, `npm run flow` e `pytest` passam, ou toda falha é
    registrada com causa e decisão antes da integração.
14. CA-RV-14: o aviso de demonstração continua visível em todas as páginas.

## Testes esperados

### Estratégia funcional

- Linha de base antes de qualquer mudança visual: executar `pytest`, `npm test`, `npm run smoke`,
  `npm run flow` e `npm run a11y` no estado atual e registrar o resultado, incluindo as violações
  de acessibilidade existentes, para distinguir falhas pré-existentes de regressões.
- `pytest`: confirma que o backend não foi afetado (usa banco temporário próprio).
- `cd tests/frontend && npm ci && npm test`: testes em DOM simulado (ADR-020), incluindo
  `navigation.test.mjs`.
- `npm run smoke`: carregamento das páginas.
- `npm run flow`: fluxos de evolução, farmácia, portal e cuidado, pelos seletores preservados.
- `npm run flow` e `npm run a11y` gravam dados: o servidor deve apontar para uma cópia do banco
  descartável (`%TEMP%\healthos-ap2\`), nunca para o `app.db`.
- Busca automatizada (ou roteiro de `grep`) dos IDs e `data-*` de `static/js/` e `tests/frontend/`
  no HTML (CA-RV-07).
- Comparações Git de implementação e de documentação a partir do commit da spec, conforme
  CA-RV-09; CA-RV-10 conferido na mesma comparação.

### Estratégia visual

- Capturas do portal e de pelo menos uma página interna de `static/pages/` nas seis larguras de
  referência, antes e depois, guardadas fora do repositório e citadas no registro da sessão.
- Navegação compartilhada nas 15 páginas (portal e 14 páginas de `static/pages/`), antes e depois:
  logotipo, grupos do menu, aviso de demonstração e ausência de sobreposição com o conteúdo,
  conferidos em 1440 px (barra completa) e em 390 px (menu móvel aberto e fechado), com captura
  ou registro por página (CA-RV-01 e CA-RV-14).
- Verificação manual no Edge: navegação por teclado (Tab, Shift+Tab, Enter, Esc nos modais), foco
  visível, zoom de 200% e `prefers-reduced-motion`.
- Tabela de contrastes das combinações novas (CA-RV-06).
- Conferência de peso e licença da imagem do banner (CA-RV-03).
- Teste novo só se necessário para algum critério, como a ausência de `img` em `#app-nav`, que já
  existe; testes novos ou alterados são declarados no registro da sessão.

## Etapas futuras de implementação

Cada etapa exige autorização própria, termina com evidências e termina com commit separado.

0. Commit da spec e do ADR-029, referência das comparações do CA-RV-09.
1. Linha de base: executar os testes atuais (incluindo `npm run smoke`), registrar as violações
   de acessibilidade existentes e capturar as telas de referência.
2. Fundamentos: custom properties `--hos-*` e classes `hos-*` em CSS, sem aplicá-las ainda.
3. Logotipo e favicon: símbolo SVG, inserção em `layout.js` e novo `favicon.svg`.
4. Barra de navegação e aviso de demonstração com as novas classes.
5. Banner hero: imagem, créditos e marcação no portal.
6. Portal: cabeçalho, abas (`ACTIVE_TAB`/`INACTIVE_TAB`), cartões e modais.
7. Revisão final: responsividade, acessibilidade, testes completos, capturas, `CHANGELOG.md`
   (versão 1.15.0), registros da sessão e diário, e pull request para a `main`.
