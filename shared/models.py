
from typing import List, Optional, Literal
from pydantic import BaseModel, Field


class Source(BaseModel):
    filename: str
    pages: List[int] = Field(default_factory=list)
    excerpt: Optional[str] = None


class Condition(BaseModel):
    field: str
    operator: str
    value: str
    explanation: Optional[str] = None
    source: Optional[Source] = None


class RequiredDocument(BaseModel):
    id: str
    name: str
    mandatory: bool = True
    validity_days: Optional[int] = None
    issued_by_procedure_id: Optional[str] = None
    issuing_authority: Optional[str] = None
    source: Optional[Source] = None


class Procedure(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    organism: Optional[str] = None
    prerequisites: List[str] = Field(default_factory=list)
    required_documents: List[RequiredDocument] = Field(default_factory=list)
    conditions: List[Condition] = Field(default_factory=list)
    processing_days: Optional[int] = None
    deadline_days: Optional[int] = None
    status: Literal["draft", "validated"] = "draft"
    source: Source
