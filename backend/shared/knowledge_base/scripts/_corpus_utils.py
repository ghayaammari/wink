"""Helpers partages par collect_compliance / chunk_and_embed_compliance /
verify_corpus — LECTURE SEULE sur la base, aucun import metier.

Factorises pour une seule raison : `pg_get_constraintdef` renvoie la
definition de la CHECK sous la forme

    CHECK (((domaine)::text = ANY ((ARRAY['dbe'::character varying,
    'ai_act'::character varying, ...])::text[])))

Un `split("'::character varying")` laissait l'apostrophe ouvrante collee a
chaque valeur (`"'dbe"`) et inserait des chaines vides, ce qui faisait
croitre, a tort, que les 5 domaines de conformite etaient refuses par la
contrainte et bloquait `collect_compliance.py` avant meme la premiere
collecte (constate le 26/09/2026). D'ou le `re` ci-dessous : on capture ce
qui est entre les apostrophes, proprement.
"""
from __future__ import annotations

import re

from sqlalchemy import text

from backend.shared.database import engine

_VALEUR_PG = re.compile(r"'([^']+)'::character varying")


def colonnes(table: str) -> set[str]:
    with engine.connect() as conn:
        return {
            r[0]
            for r in conn.execute(
                text(
                    "select column_name from information_schema.columns "
                    "where table_schema = 'public' and table_name = :t"
                ),
                {"t": table},
            )
        }


def table_existe(table: str) -> bool:
    with engine.connect() as conn:
        return bool(
            conn.execute(
                text(
                    "select count(*) from information_schema.tables "
                    "where table_schema = 'public' and table_name = :t"
                ),
                {"t": table},
            ).scalar()
        )


def domaines_autorises() -> set[str]:
    """Domaines acceptes par ck_content_embeddings_domaine. Set vide si la
    contrainte n'existe pas (a traiter comme un prealable manquant par
    l'appelant, pas comme "tout est autorise")."""
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "select pg_get_constraintdef(oid) from pg_constraint "
                "where conrelid = 'content_embeddings'::regclass and contype = 'c' "
                "and conname = 'ck_content_embeddings_domaine'"
            )
        ).fetchall()
    if not rows:
        return set()
    return set(_VALEUR_PG.findall(rows[0][0]))


def compter(sql: str, **params) -> int:
    with engine.connect() as conn:
        return conn.execute(text(sql), params).scalar()


def par_statut(table: str) -> dict[str, int]:
    with engine.connect() as conn:
        return {
            r[0]: r[1]
            for r in conn.execute(text(f"select statut_contenu, count(*) from {table} group by 1"))
        }
