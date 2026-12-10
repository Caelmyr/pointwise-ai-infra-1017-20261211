from dataclasses import dataclass

from ..corpus.contracts import key

# Default policy for a window that is only partially trained: keep the full
# training reservation so a recovery can rescan the whole window.  Successor
# jobs keep waiting until training proves every valid position.
RETAIN = 'retain'
# Alternative: release only the budget backed by proven distinct positions.
# The remaining reservation must still cover every unproven valid position.
EARLY = 'early-release'
POLICIES = (RETAIN, EARLY)


@dataclass(frozen=True, slots=True)
class Release:
    cycle: str
    job: str
    grant: str
    policy: str

    @classmethod
    def read(cls, body):
        policy = body.get('policy', RETAIN)
        if policy not in POLICIES:
            raise ValueError(f'unknown release policy {policy!r}')
        return cls(key(body['cycle']), key(body['job']), key(body['grant']), policy)


@dataclass(frozen=True, slots=True)
class Claim:
    cycle: str
    grant: str
    job: str
    request: str

    @classmethod
    def read(cls, body):
        return cls(*(key(body[name]) for name in ('cycle', 'grant', 'job', 'request')))
