"""Tenant model (V5 section 3).

Shared standards belong to the tenant "public" and are processed once. A client's own documents
belong to the client's tenant. A client reads its own rows and the public rows, never another's.
"""
from dataclasses import dataclass

PUBLIC_TENANT = "public"


@dataclass(frozen=True)
class Principal:
    tenant_id: str
    user_id: str
    role: str | None = None


@dataclass(frozen=True)
class Scope:
    """Access boundary of one tenant. Scope("public") sees shared rows only."""

    tenant_id: str

    @property
    def tenants(self) -> list[str]:
        return list(dict.fromkeys([self.tenant_id, PUBLIC_TENANT]))

    @classmethod
    def for_user(cls, principal: Principal) -> "Scope":
        return cls(principal.tenant_id)

    @classmethod
    def for_document(cls, document: dict) -> "Scope":
        return cls(document["tenant_id"])


def ownership(document: dict) -> dict:
    """Columns every row derived from a document inherits (the tenant is set by the repository)."""
    return {"source_owner": document["source_owner"], "ingestion_run_id": document["ingestion_run_id"]}
