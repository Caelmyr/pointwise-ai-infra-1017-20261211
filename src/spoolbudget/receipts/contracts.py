from dataclasses import dataclass

from ..corpus.contracts import integer, key


@dataclass(frozen=True, slots=True)
class Acknowledgment:
    chunk: str
    attempt: int
    count: int
    status: str
    worker: str

    @classmethod
    def read(cls, raw):
        status = raw['status']
        if status not in ('ok', 'interrupted', 'bad'):
            raise ValueError('invalid completion status')
        value = integer(raw.get('count', 0))
        if status == 'bad' and value:
            raise ValueError('bad receipt must have zero reported tokens')
        return cls(key(raw['chunk']), integer(raw['attempt'], bottom=1), value, status,
                   key(raw.get('worker', 'local')))
