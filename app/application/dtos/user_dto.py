from pydantic import BaseModel, EmailStr, Field
from typing import Optional
import uuid


class UserCreateDTO(BaseModel):
    """DTO para a criação de um novo usuário pelo administrador do sistema (ADR-031)."""
    full_name: str = Field(..., min_length=3, max_length=255)
    email: EmailStr
    cpf: str = Field(..., pattern=r'^\d{3}\.\d{3}\.\d{3}-\d{2}$|^\d{11}$')
    # A política (RS-02) é conferida no serviço; aqui só o limite de tamanho.
    password: str = Field(..., min_length=1, max_length=128)
    phone: Optional[str] = None
    role: str = Field(..., max_length=40)
    professional_id: Optional[uuid.UUID] = None
    patient_id: Optional[uuid.UUID] = None
    sector: Optional[str] = Field(None, max_length=30)


class UserUpdateDTO(BaseModel):
    """DTO para atualização de dados do usuário."""
    full_name: Optional[str] = None
    phone: Optional[str] = None
    is_active: Optional[bool] = None


class RoleAssignDTO(BaseModel):
    """Perfil e vínculos da conta. Só o administrador do sistema atribui (RS-12)."""
    role: str = Field(..., max_length=40)
    professional_id: Optional[uuid.UUID] = None
    patient_id: Optional[uuid.UUID] = None
    sector: Optional[str] = Field(None, max_length=30)


class UserResponseDTO(BaseModel):
    """DTO para retorno de dados do usuário (omite a senha)."""
    id: uuid.UUID
    full_name: str
    # str (e não EmailStr): a resposta apenas devolve o que já está gravado, e o
    # usuário de demonstração usa o domínio reservado ".local".
    email: str
    cpf: str
    phone: Optional[str]
    is_active: bool
    role: Optional[str] = None
    professional_id: Optional[uuid.UUID] = None
    patient_id: Optional[uuid.UUID] = None
    sector: Optional[str] = None
    is_demo: bool = False
