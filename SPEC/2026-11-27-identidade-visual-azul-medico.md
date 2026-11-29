# Identidade visual "azul médico" (2026-11-27)

Spec da AP2. **Substitui** `SPEC/2026-11-17-redesign-visual.md` (o redesign de 17/11 nunca foi
publicado; os arquivos dele ficaram fora do repositório). Aprovação da equipe: pendente.

## O quê e por quê

Uma identidade única para todo o HealthOS, com aparência de software hospitalar: medicina,
tecnologia, confiança, segurança e acolhimento. Os painéis continuam diferentes por perfil (paciente,
médico, enfermagem, profissional de saúde, laboratório, farmácia, administrativo e administrador),
mas com a mesma identidade: não há oito temas.

Só aparência. Não muda autenticação, permissões, escopos, banco, modelos nem funcionalidades.

## Paleta oficial

| Papel | Cor | Uso |
|---|---|---|
| Azul médico | `#1479B8` | ações principais, item ativo do menu, série 1 dos gráficos |
| Verde saúde | `#16A085` | marca (pulso), indicador do item ativo, série 3, "bom" no Health Score |
| Branco | `#FFFFFF` | cards, cabeçalho, modais |
| Azul profundo | `#183B56` | menu lateral, títulos |
| Fundo suave | `#F3F7FA` | fundo das páginas |
| Texto principal | `#263746` | texto |
| Bordas | `#E1EAF0` | cards e divisórias |

Estados (sempre com ícone + texto): sucesso `#0E6B59` sobre `#E8F8F4`; alerta `#8A5300` sobre
`#FFF4DC`; erro `#B42318` sobre `#FDECEA`; informação `#10629A` sobre `#EEF6FC`. Todos passam 4,5:1.

## Como foi aplicada

- `static/js/core/theme.js` (novo): configura o Tailwind (CDN) de todas as páginas. As escalas
  `blue`/`sky` passam a ser o azul médico (600 = `#1479B8`, branco sobre ele 4,7:1), `slate`/`gray`
  os neutros azulados (50 = fundo, 200 = bordas, 800 = texto, 900 = azul profundo) e
  `green`/`emerald`/`teal` o verde saúde (500 = `#16A085`; botões usam 600/700). Assim a identidade
  chega a todas as páginas sem mexer na lógica delas. Cantos discretamente arredondados (`xl`, `2xl`).
- `static/css/app.css`: tokens (`--hos-*`), menu lateral, cabeçalho, cards, modais, campos, estados,
  gráficos, selos de resultado e medidor.
- `static/js/core/layout.js`: **menu lateral** em azul profundo (fixo a partir de 1024 px; gaveta
  abaixo disso, aberta pelo botão do cabeçalho, fechada por botão, clique no fundo ou Esc, com o foco
  devolvido ao botão), seções recolhíveis (Para você, Atendimento, Gestão), cabeçalho com título da
  página, busca, sino, sessão e Sair, link "Pular para o conteúdo". Os itens e links do menu não mudam.
- Logotipo: cruz branca em azul médico com pulso em verde saúde, inline (menu e telas de acesso) e em
  `static/favicon.svg`.
- `static/js/core/dom.js`: estados padronizados — carregando (ícone animado), vazio (ícone + borda
  tracejada), erro (mensagens "Erro: ..." com ícone e cor de erro) e notificações (info, sucesso,
  erro) com ícone.
- `static/js/components/profile.js`: o sino tem nome acessível desde o início e o nome inclui o número
  visível (corrige `link-name` e `label-content-name-mismatch` que o axe apontava nos perfis Farmácia e
  Administrador).
- Gráficos: séries azul médico `#1479B8`, laranja `#CC6A2C` e verde saúde `#16A085`, validadas
  (faixa de luminosidade, croma, separação para daltonismo — pior par ΔE 11,5 —, visão normal e
  contraste 3:1 com o branco). Legenda e "Ver como tabela" continuam.
- Tipografia: Inter (400–800), números tabulares nos gráficos.
- Todas as páginas (`index.html`, `static/pages/*.html`, login, cadastro, recuperação e redefinição
  de senha) carregam `theme.js` logo depois do Tailwind.

Nenhum dado fictício novo: gráficos e indicadores continuam vindo da API.

## Verificação

- Capturas antes/depois dos oito perfis (painel em 1440 e 390 px), das 15 páginas (médico, 1440 e
  390 px), do login e do menu móvel aberto.
- axe (WCAG 2.0/2.1/2.2 A e AA) e rolagem horizontal nas mesmas telas: 57 de 57 sem problemas
  (antes: 51 de 57, só os problemas do sino).
- `tests/frontend/navigation.test.mjs`: o menu "Para você" agora existe uma vez (o menu lateral é o
  mesmo no computador e no celular); seções começam abertas e recolhem; teste novo da gaveta (abre,
  Esc fecha e devolve o foco) e do link para o conteúdo.
