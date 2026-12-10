from dataclasses import dataclass

from ..corpus.contracts import integer, key


@dataclass(frozen=True, slots=True)
class Mark:
    cycle: str
    job: str
    checkpoint: str
    tick: int

    @classmethod
    def load(cls, body):
        return cls(key(body['cycle']), key(body['job']), key(body['checkpoint']), integer(body['tick']))


@dataclass(frozen=True, slots=True)
class Restart:
    cycle: str
    job: str
    from_mark: str

    @classmethod
    def load(cls, body):
        return cls(key(body['cycle']), key(body['job']), key(body['from_checkpoint']))
