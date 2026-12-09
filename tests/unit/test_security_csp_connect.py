"""The About sheet's probe claims the page's own policy refuses a request to any other address.

That claim holds only while the served policy lets the page connect to itself and to nothing else.
The tests here read the served Content-Security-Policy header and pin its connect-src directive:
`'self'` alone, with no wildcard, no scheme source (`http:`, `https:`) and no host source. They are
no use if the parser cannot fail, so the same parser is also run on hand-made bad policies.
"""

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.config import load_settings
from app.main import create_app
from app.security import CSP


def _client(tmp_path):
    return TestClient(create_app(replace(load_settings({}), model_dir=tmp_path / "none")))


def _sources(policy: str, directive: str) -> list[str] | None:
    """The source list of one directive, or None when the policy has no such directive."""
    for part in policy.split(";"):
        tokens = part.split()
        if tokens and tokens[0] == directive:
            return tokens[1:]
    return None


def _connect_problems(policy: str) -> list[str]:
    """What is wrong with the connect-src directive of a policy; an empty list means it is closed."""
    sources = _sources(policy, "connect-src")
    if sources is None:
        return ["the policy has no connect-src directive"]
    problems = [] if "'self'" in sources else ["connect-src does not allow 'self'"]
    for source in sources:
        if source == "'self'":
            continue
        if source == "*":
            kind = "a wildcard"
        elif source.endswith(":"):
            kind = "a scheme source"
        elif source.startswith("'"):
            kind = "a keyword other than 'self'"
        else:
            kind = "a host source"
        problems.append(f"connect-src has {kind}: {source}")
    return problems


def test_the_served_policy_lets_the_page_connect_to_itself_and_nowhere_else(tmp_path):
    served = _client(tmp_path).get("/").headers["content-security-policy"]
    assert "connect-src 'self'" in served
    sources = _sources(served, "connect-src")
    assert sources == ["'self'"]
    for source in sources:
        assert source != "*"
        assert source not in {"http:", "https:"}
        assert not source.startswith(("http:", "https:", "ws:", "wss:"))
    assert _connect_problems(served) == []


@pytest.mark.parametrize(
    ("policy", "expected"),
    [
        ("default-src 'self'; connect-src *", ["a wildcard"]),
        ("default-src 'self'; connect-src 'self' https:", ["a scheme source"]),
        ("default-src 'self'; connect-src 'self' http:", ["a scheme source"]),
        ("default-src 'self'; connect-src 'self' https://api.example.com", ["a host source"]),
        ("default-src 'self'; connect-src 'self' api.example.com", ["a host source"]),
        ("default-src 'self'; connect-src 'self' wss://x.example", ["a host source"]),
        ("default-src 'self'; connect-src 'self' 'unsafe-inline'", ["a keyword other than"]),
        ("default-src 'self'; connect-src 'none'", ["does not allow 'self'"]),
        ("default-src 'self'; img-src 'self'", ["no connect-src directive"]),
    ],
)
def test_the_checker_flags_a_policy_that_opens_connect_src(policy, expected):
    problems = _connect_problems(policy)
    assert problems
    for text in expected:
        assert any(text in problem for problem in problems), (text, problems)


def test_one_hand_mutation_of_the_constant_makes_the_pin_fail():
    assert _connect_problems(CSP) == []
    mutated = CSP.replace("connect-src 'self'", "connect-src *")
    assert mutated != CSP
    assert "connect-src 'self'" not in mutated
    assert _sources(mutated, "connect-src") == ["*"]
    problems = _connect_problems(mutated)
    assert any("a wildcard" in problem for problem in problems)
    assert any("does not allow 'self'" in problem for problem in problems)
