"""`contracts.lock.json` - the schema registry, committed to git.

The lock records every published contract version. CI runs
`strata contracts check`, which fails when an installed contract has drifted
from its locked snapshot in a breaking way or when a locked contract has
disappeared. Compatible growth is allowed and is written back by
`strata contracts lock`.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from strata.contracts.compat import CompatReport, ContractSnapshot, diff
from strata.contracts.registry import ContractRegistry

LOCK_FORMAT = 1
DEFAULT_LOCK_PATH = Path("contracts.lock.json")


@dataclass(frozen=True)
class LockViolation:
    qualified: str
    reason: str
    report: CompatReport | None = None

    def __str__(self) -> str:
        lines = [f"{self.qualified}: {self.reason}"]
        if self.report is not None:
            lines.extend(f"    {change}" for change in self.report.breaking)
        return "\n".join(lines)


@dataclass(frozen=True)
class LockStatus:
    violations: tuple[LockViolation, ...]
    unlocked: tuple[str, ...]
    evolved: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.violations


class ContractLock:
    def __init__(self, snapshots: dict[str, ContractSnapshot] | None = None) -> None:
        self.snapshots: dict[str, ContractSnapshot] = dict(snapshots or {})

    @classmethod
    def read(cls, path: Path = DEFAULT_LOCK_PATH) -> ContractLock:
        if not path.exists():
            return cls()
        payload = json.loads(path.read_text())
        if payload.get("format") != LOCK_FORMAT:
            raise ValueError(f"{path}: unsupported lock format {payload.get('format')!r}")
        return cls(
            {q: ContractSnapshot.from_dict(s) for q, s in payload.get("contracts", {}).items()}
        )

    def write(self, path: Path = DEFAULT_LOCK_PATH) -> None:
        payload = {
            "format": LOCK_FORMAT,
            "contracts": {q: self.snapshots[q].to_dict() for q in sorted(self.snapshots)},
        }
        path.write_text(json.dumps(payload, indent=2, sort_keys=False) + "\n")

    def check(self, registry: ContractRegistry) -> LockStatus:
        installed = {c.spec.qualified: ContractSnapshot.of(c) for c in registry}
        violations: list[LockViolation] = []
        evolved: list[str] = []

        for qualified, locked in self.snapshots.items():
            current = installed.get(qualified)
            if current is None:
                violations.append(
                    LockViolation(qualified, "published contract is no longer installed")
                )
                continue
            report = diff(locked, current)
            if not report.compatible:
                violations.append(
                    LockViolation(
                        qualified,
                        "breaking change to a published version - publish a new version instead",
                        report,
                    )
                )
            elif report.changes:
                evolved.append(qualified)

        unlocked = tuple(sorted(set(installed) - set(self.snapshots)))
        return LockStatus(tuple(violations), unlocked, tuple(evolved))

    def updated(self, registry: ContractRegistry) -> ContractLock:
        """A new lock reflecting `registry`. Refuses if the check fails."""
        status = self.check(registry)
        if not status.ok:
            raise ValueError("refusing to lock: " + "; ".join(map(str, status.violations)))
        return ContractLock({c.spec.qualified: ContractSnapshot.of(c) for c in registry})
