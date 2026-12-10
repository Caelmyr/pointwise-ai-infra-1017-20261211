from dataclasses import dataclass
from re import fullmatch

MAX_POSITIONS = 10_000_000


def key(value):
    if not isinstance(value, str) or not fullmatch('[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,95}', value):
        raise ValueError(f'invalid name {value!r}')
    return value


def integer(value, *, bottom=0, top=MAX_POSITIONS):
    if type(value) is not int or not bottom <= value <= top:
        raise ValueError(f'expected integer within {bottom}..{top}')
    return value


@dataclass(frozen=True, slots=True)
class Span:
    first: int
    end: int

    @classmethod
    def parse(cls, raw, length):
        if not isinstance(raw, (tuple, list)) or len(raw) != 2:
            raise ValueError('range requires first and end')
        first, end = raw
        return cls(integer(first, top=length - 1), integer(end, bottom=first + 1, top=length))

    @property
    def size(self):
        return self.end - self.first

    def pairs(self):
        return [self.first, self.end]
