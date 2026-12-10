from dataclasses import dataclass
from fractions import Fraction

from ..corpus.contracts import key


@dataclass(frozen=True, slots=True)
class Snapshot:
    plan: str
    window: str
    expected: int
    scheduled: int
    finished: int
    interrupted: int
    pending_chunks: tuple[str, ...]

    @property
    def utilization(self):
        return None if not self.expected else Fraction(self.finished, self.expected)

    def export(self):
        used = self.utilization
        return {'plan': self.plan, 'window': self.window, 'expected': self.expected, 'scheduled': self.scheduled,
                'reported_done': self.finished, 'incomplete_tokens': self.interrupted,
                'pending_chunks': list(self.pending_chunks), 'done_ratio': None if used is None else str(used),
                'state': 'empty' if used is None else ('ready' if used >= 1 else 'waiting')}


@dataclass(frozen=True, slots=True)
class Frame:
    plan: str
    worker: str | None

    @classmethod
    def read(cls, data):
        worker = data.get('worker')
        return cls(key(data['plan']), key(worker) if worker is not None else None)
