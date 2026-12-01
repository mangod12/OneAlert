"""Endpoints that start LLM-backed agent runs must carry their own rate limit."""
from backend.middleware.rate_limiter import limiter
from backend.routers import cases, hunt


def _limited(func) -> bool:
    return f"{func.__module__}.{func.__name__}" in limiter._route_limits


def test_agent_run_endpoints_have_route_limits():
    assert _limited(hunt.start_hunt)
    assert _limited(cases.run_agent_pipeline)
    assert _limited(cases.auto_triage)
