"""Isole les tests de l'état partagé des clés Groq.

`document_audit_llm_service._POOLS` est volontairement un état de PROCESSUS (une clé en
pause le reste d'un audit à l'autre). Entre deux tests, il faut le vider, et ne pas laisser
`GROQ_API_KEYS_audit_agent` du shell du développeur changer le résultat.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://u:p@localhost/x")


@pytest.fixture(autouse=True)
def _cles_groq_isolees(monkeypatch):
    try:
        from backend.entrepreneur.services import document_audit_llm_service as svc
    except Exception:  # noqa: BLE001 - un test d'agent pur n'a pas besoin du backend
        yield
        return
    monkeypatch.delenv(svc.VARIABLE_CLES, raising=False)
    svc._POOLS.clear()
    yield
    svc._POOLS.clear()
