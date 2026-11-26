"""Busca global por pacientes, profissionais, medicamentos, exames, faturas e relatórios."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.dtos.search_dto import SearchResultDTO
from app.application.services.access_context import AccessContext
from app.application.use_cases.search_use_case import MAX_LENGTH, SearchUseCase
from app.infrastructure.persistence.database import get_db
from app.infrastructure.persistence.repositories.sqlalchemy_search_queries import SQLAlchemySearchQueries
from app.presentation.api.security import access_context, clinical_content_allowed

router = APIRouter(tags=["Busca"])


async def get_search(session: AsyncSession = Depends(get_db)) -> SearchUseCase:
    return SearchUseCase(SQLAlchemySearchQueries(session))


@router.get("/search", response_model=SearchResultDTO, summary="Busca global (mínimo de 2 caracteres)")
async def search(q: str = Query(..., max_length=MAX_LENGTH, description="Nome, CPF, registro, código de amostra, nº de fatura..."),
                 per_group: int = Query(5, ge=1, le=20), use_case: SearchUseCase = Depends(get_search),
                 context: AccessContext = Depends(access_context)):
    return await use_case.search(q, per_group, excluded_groups(context))


def excluded_groups(context: AccessContext) -> frozenset[str]:
    """Grupos que o perfil da sessão não recebe (ADR-031). "Exames" junta paciente, amostra e exame:
    só perfis com `exam:read` que acessam conteúdo clínico (Fase 1: contas de demonstração clínicas).
    "Faturas" junta paciente e fatura: só quem tem `finance:read`."""
    excluded = set()
    if not (context.can("exam:read") and clinical_content_allowed(context)):
        excluded.add("exames")
    if not context.can("finance:read"):
        excluded.add("faturas")
    return frozenset(excluded)
