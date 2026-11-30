# Ambientes do HealthOS (AP1)

Identificação das publicações conhecidas do código deste repositório e da sua relação com o fork da
AP2. Estado conferido em 30/11/2026.

## Este repositório e o fork da AP2

- Este repositório (`Mylena1408/dsai-ap1--HealthOS-`) contém o HealthOS da AP1, versão 1.14.0, no
  commit `83623a9` da `main`.
- A equipe da AP2 mantém um fork em
  [`necita/dsai-ap2--HealthOS-`](https://github.com/necita/dsai-ap2--HealthOS-), que parte desse
  mesmo commit (tag `ap1-base`) e acrescenta, entre outros itens, autenticação obrigatória. As
  mudanças do fork não existem neste repositório.

## Publicações do código do AP1

| | Serviço original | Publicação independente |
|---|---|---|
| Endereço | https://dsai-ap1-healthos.onrender.com (citado no README) | https://mylena1408-dsai-ap1-healthos.onrender.com |
| Responsável | Equipe da AP1 | Equipe da AP2, para referência e comparação |
| Código | Este repositório | Este repositório, `main` (`83623a9`), sem alterações |
| Banco | PostgreSQL do Render da equipe original (conforme README) | PostgreSQL 18 próprio no Render (`dsai-ap1-db`), workspace `HealthOS AP1`, Oregon |

A configuração da publicação independente está em [`DEPLOY_RENDER.md`](DEPLOY_RENDER.md).

## Acesso

Não há contas de login: o perfil (paciente, médico, enfermagem, farmácia etc.) é escolhido no
próprio navegador. A inicialização cria apenas o usuário interno `medico.demo@healthos.local`, dono
da agenda de demonstração. Com `SEED_DEMO_DATA=True`, são criados também profissionais e pacientes
fictícios (ver [`DADOS_DE_EXEMPLO.md`](DADOS_DE_EXEMPLO.md)); na publicação independente essa opção
está desligada.

## Isolamento

- Cada publicação usa apenas o próprio banco. Nenhuma delas compartilha banco, variáveis ou
  Environment Group com o serviço da AP2 (`dsai-ap2-healthos`), que roda em outro workspace e outro
  banco.
- Nenhum segredo (`DATABASE_URL`, `SECRET_KEY`, senhas) é versionado; os valores ficam só no painel
  do Render.

## Aviso de segurança

Esta versão não tem autenticação: a API aceita leitura e escrita sem login (ADR-002 em
[`DECISOES.md`](DECISOES.md)). Qualquer pessoa com o endereço público pode alterar os dados, por isso
os bancos das publicações devem conter apenas dados fictícios.
