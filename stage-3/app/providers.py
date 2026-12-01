"""Provider calls through web_router, with unit accounting (stage-1.md §9)."""
from __future__ import annotations

import asyncio
import os
from urllib.parse import urlparse

from web_router import AsyncWebRouter

BUDGET = 80
SEARCH_COST = {"lite": 1, "fast": 5, "deep": 15}
EXTRACT_COST = 3  # stage 2: Nimble extract rendered in a browser (page text)
RESEARCH_COST = 25


def is_live() -> bool:
    base = os.environ.get("NIMBLE_BASE_URL")
    if base is None:
        return True
    return (urlparse(base).hostname or "") == "sdk.nimbleway.com"


CALL_TIMEOUT = 60.0 if is_live() else 40.0
RESEARCH_WAIT = 200.0 if is_live() else 60.0

_router: AsyncWebRouter | None = None


def router() -> AsyncWebRouter:
    global _router
    if _router is None:
        cfg = {"timeout": CALL_TIMEOUT, "max_retries": 0}
        _router = AsyncWebRouter("nimble", provider_config={"nimble": cfg})
    return _router


def _status_of(exc: BaseException):
    """The HTTP status a provider refused the call with, or None when no answer arrived."""
    seen = set()
    stack = [exc]
    while stack:
        e = stack.pop()
        if e is None or id(e) in seen:
            continue
        seen.add(id(e))
        for attr in ("status_code", "status"):
            v = getattr(e, attr, None)
            if isinstance(v, int) and v >= 400:
                return v
        resp = getattr(e, "response", None)
        v = getattr(resp, "status_code", None)
        if isinstance(v, int) and v >= 400:
            return v
        stack += [getattr(e, "original", None), e.__cause__, e.__context__]
    return None


class Budget:
    """Spending of one build; reserve before each call so the total never exceeds 80."""

    def __init__(self, on_spend):
        self.spent = 0
        self.on_spend = on_spend

    def can(self, cost: int) -> bool:
        return self.spent + cost <= BUDGET

    def reserve(self, cost: int) -> bool:
        if not self.can(cost):
            return False
        self.spent += cost
        return True

    def refund(self, cost: int):
        self.spent -= cost

    def commit(self, cost: int):
        self.on_spend(cost)


async def _call(budget: Budget, cost: int, fn, retries: int = 3, timeout: float = CALL_TIMEOUT + 5,
                refund_any_status: bool = True):
    """Run one provider call; returns (ok, result). Refusals cost nothing and are retried.

    refund_any_status=False (extract): only a 429 or 5xx is a refusal; any other failure, such as
    a page the provider answers with a failed status, costs its units (§9)."""
    for attempt in range(retries + 1):
        if not budget.reserve(cost):
            return False, None
        try:
            res = await asyncio.wait_for(fn(), timeout=timeout)
            budget.commit(cost)
            return True, res
        except asyncio.CancelledError:
            budget.commit(cost)
            raise
        except BaseException as e:  # noqa: BLE001
            status = _status_of(e) if not isinstance(e, asyncio.TimeoutError) else None
            refused = status is not None and (refund_any_status or status == 429 or status >= 500)
            if not refused:
                # no answer arrived (timeout, connection) or answered with no page: costs its units
                budget.commit(cost)
                return False, e
            budget.refund(cost)
            if attempt < retries and (status == 429 or status >= 500):
                await asyncio.sleep(1.2)
                continue
            return False, e
    return False, None


async def search(budget: Budget, query: str, depth: str = "lite"):
    r = router()
    return await _call(budget, SEARCH_COST[depth],
                       lambda: r.search(query, provider="nimble", search_depth=depth, max_results=10))


async def extract(budget: Budget, url: str):
    r = router()
    return await _call(budget, EXTRACT_COST, lambda: r.extract(url, provider="nimble",
                                         provider_options={"render": True}),
                       refund_any_status=False)


SCHEMA = {
    "type": "object",
    "properties": {
        "legal_name": {"type": ["string", "null"], "description": "registered legal name"},
        "hq_city": {"type": ["string", "null"], "description": "headquarters city"},
        "ceo": {"type": ["string", "null"], "description": "chief executive's full name"},
        "founded_year": {"type": ["integer", "null"], "description": "year founded"},
        "headcount_range": {"type": ["string", "null"], "description": "employee count range"},
        "funding_total": {"type": ["integer", "null"], "description": "total equity funding in USD"},
    },
}


async def research(budget: Budget, domain: str):
    r = router()
    q = (f"Company profile of {domain}: legal_name, hq_city, ceo, founded_year, "
         f"headcount_range, funding_total.")
    return await _call(budget, RESEARCH_COST,
                       lambda: r.research(q, provider="nimble", output_schema=SCHEMA,
                                          timeout=RESEARCH_WAIT),
                       retries=3, timeout=RESEARCH_WAIT + 10)
