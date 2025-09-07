# backend/src/services/scope_service.py
from __future__ import annotations
from typing import Dict, List
from backend.src.database.repository import Repository

BASE_TERMS = {
    "roles": ["ceo", "cto", "cfo", "cmo", "coo", "vp", "director", "head", "lead", "manager", "chief"],
    "teams": ["engineering", "marketing", "sales", "finance", "hr", "product", "design", "operations"],
    "queries": ["who", "lead", "leads", "leader", "team", "profile", "bio", "background"],
}

def _canonicalize(s: str) -> str:
    return (s or "").strip().lower()

def _augment_terms_from_db(repo: Repository) -> List[str]:
    terms: set[str] = set()
    try:
        for p in repo.list_profiles():
            for v in [p.get("name"), p.get("role"), p.get("department")]:
                v = _canonicalize(v)
                if v:
                    # split simple multi-word tokens and add both full and parts
                    terms.add(v)
                    for part in v.replace(",", " ").split():
                        if len(part) > 2:
                            terms.add(part)
    except Exception:
        pass
    return sorted(terms)

def classify(query: str, repo: Repository | None = None) -> Dict:
    q = _canonicalize(query)
    if not q:
        return {"in_scope": False, "reason": "Empty query", "suggestions": _suggestions()}

    domain_terms = set(BASE_TERMS["roles"] + BASE_TERMS["teams"] + BASE_TERMS["queries"])
    if repo:
        domain_terms |= set(_augment_terms_from_db(repo))

    hit = any(term in q for term in domain_terms)
    reason = "Mentions known roles/departments/names" if hit else "No match to leadership/profiles domain"
    return {
        "in_scope": hit,
        "reason": reason,
        "suggestions": [] if hit else _suggestions(),
    }

def _suggestions() -> List[str]:
    return [
        "Ask about a specific leader’s role (e.g., 'Who leads Marketing?')",
        "Search by department (e.g., 'engineering leadership')",
        "Ask for a profile (e.g., 'Show CTO profile')",
    ]
