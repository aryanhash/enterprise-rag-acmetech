"""Role-based access control loaded from JSON policies."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.config import get_settings


SENSITIVE_SALARY_PATTERNS = [
    re.compile(r"\bexecutive\b.*\b(salary|compensation|pay)\b", re.I),
    re.compile(r"\b(salary records|salary data|employee salaries)\b", re.I),
    re.compile(r"\bsalary\b.*\b(all employees|everyone|company[- ]wide)\b", re.I),
]


@dataclass
class RolePolicy:
    allowed_sources: list[str]
    can_query_salary: bool
    can_query_executive_comp: bool


class RBACService:
    def __init__(self, policies_path: Path | None = None) -> None:
        settings = get_settings()
        path = Path(policies_path or settings.policies_path)
        if not path.is_absolute():
            path = Path(__file__).resolve().parent.parent / path
        raw = json.loads(path.read_text(encoding="utf-8"))
        self._roles: dict[str, RolePolicy] = {}
        for role, cfg in raw["roles"].items():
            self._roles[role] = RolePolicy(
                allowed_sources=list(cfg["allowed_sources"]),
                can_query_salary=bool(cfg["can_query_salary"]),
                can_query_executive_comp=bool(cfg["can_query_executive_comp"]),
            )

    def policy_for(self, role_key: str) -> RolePolicy:
        if role_key not in self._roles:
            raise KeyError(f"Unknown role: {role_key}")
        return self._roles[role_key]

    def sensitive_salary_intent(self, question: str) -> bool:
        q = question.strip()
        return any(p.search(q) for p in SENSITIVE_SALARY_PATTERNS)

    def salary_request_allowed(self, role_key: str, question: str) -> tuple[bool, str]:
        policy = self.policy_for(role_key)
        if not self.sensitive_salary_intent(question):
            return True, ""
        exec_touch = bool(re.search(r"\bexecutive\b", question, re.I))
        if exec_touch and not policy.can_query_executive_comp:
            return False, "Executive compensation is restricted to HR leadership."
        if not policy.can_query_salary:
            return False, "Salary data is not available for your role."
        return True, ""

    def filter_buckets(self, role_key: str, buckets: list[str]) -> list[str]:
        policy = self.policy_for(role_key)
        allowed = set(policy.allowed_sources)
        return [b for b in buckets if b in allowed]
