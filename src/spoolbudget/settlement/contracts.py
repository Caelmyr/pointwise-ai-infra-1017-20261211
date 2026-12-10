from dataclasses import dataclass

from ..corpus.contracts import key


@dataclass(frozen=True, slots=True)
class Release:
    cycle: str
    job: str
    grant: str

    @classmethod
    def read(cls, body):
        return cls(*(key(body[name]) for name in ('cycle', 'job', 'grant')))


@dataclass(frozen=True, slots=True)
class Claim:
    cycle: str
    grant: str
    job: str
    request: str

    @classmethod
    def read(cls, body):
        return cls(*(key(body[name]) for name in ('cycle', 'grant', 'job', 'request')))
