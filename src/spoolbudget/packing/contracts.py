from dataclasses import asdict, dataclass

from ..corpus.contracts import integer, key


@dataclass(frozen=True, slots=True)
class Slice:
    chunk: str
    doc: str
    revision: str
    first: int
    end: int
    worker: str

    @classmethod
    def load(cls, row):
        first = integer(row['first'])
        end = integer(row['end'], bottom=first+1)
        return cls(key(row['chunk']), key(row['doc']), key(row['revision']), first, end,
                   key(row.get('worker', 'local')))

    def record(self):
        return asdict(self)


@dataclass(frozen=True, slots=True)
class Plan:
    name: str
    window: str
    chunks: tuple[Slice, ...]

    @classmethod
    def load(cls, data):
        rows = data['chunks']
        if not isinstance(rows, list) or len(rows) > 100_000:
            raise ValueError('packing chunks must be a list')
        chunks = tuple(map(Slice.load, rows))
        if len({row.chunk for row in chunks}) != len(chunks):
            raise ValueError('packing chunk identities must be unique')
        return cls(key(data['plan']), key(data['window']), chunks)
