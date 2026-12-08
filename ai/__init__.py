"""ShopWise AI reasoning layer (AI Logic owner).

Backend calls the six functions below from its LangGraph nodes (contract
P1.10). ``ai/`` never imports ``backend`` or ``database`` and never touches
PostgreSQL.

BACKEND-HOOK: ``from ai.service import parse_request, extract_memories,
apply_memories, rank_offers, propose_replan, explain_result, AIServiceError``
and ``from ai.client import is_mock_mode``. The root ``pyproject.toml`` must
list the ``ai`` package (and ``google-genai>=1.0,<3.0.0``, ``pydantic>=2.8``,
``python-dotenv``, ``pytest``, ``pytest-asyncio``).
"""

from ai.client import AIServiceError, is_mock_mode
from ai.schemas import (
    MemoryCandidate,
    RankedOffer,
    ReplanDecision,
    ShoppingExplanation,
    ShoppingIntent,
)
from ai.service import (
    apply_memories,
    explain_result,
    extract_memories,
    looks_sensitive,
    parse_request,
    propose_replan,
    rank_offers,
)

__all__ = [
    "AIServiceError",
    "MemoryCandidate",
    "RankedOffer",
    "ReplanDecision",
    "ShoppingExplanation",
    "ShoppingIntent",
    "apply_memories",
    "explain_result",
    "extract_memories",
    "is_mock_mode",
    "looks_sensitive",
    "parse_request",
    "propose_replan",
    "rank_offers",
]
