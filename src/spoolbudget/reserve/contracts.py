from dataclasses import dataclass

from ..corpus.contracts import integer, key


@dataclass(frozen=True, slots=True)
class Capacity:
    cycle: str
    total: int

    @classmethod
    def parse(cls, body):
        return cls(key(body['cycle']), integer(body['total'], bottom=1))


@dataclass(frozen=True, slots=True)
class Hold:
    cycle: str
    job: str
    plan: str
    requested: int

    @classmethod
    def parse(cls, body):
        return cls(key(body['cycle']), key(body['job']), key(body['plan']), integer(body['tokens'], bottom=1))


@dataclass(frozen=True, slots=True)
class Demand:
    cycle: str
    job: str
    tokens: int

    @classmethod
    def parse(cls, body):
        return cls(key(body['cycle']), key(body['job']), integer(body['tokens'], bottom=1))
