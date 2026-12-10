from dataclasses import dataclass
from fractions import Fraction

from ..corpus.contracts import key


@dataclass(frozen=True, slots=True)
class Snapshot:
    plan: str
    window: str
    valid: int
    scheduled: int
    proven: int
    interrupted: int
    pending_chunks: tuple[str, ...]

    @property
    def utilization(self):
        # The fraction of distinct frozen valid positions with proof of work.
        return None if not self.valid else Fraction(self.proven, self.valid)

    def export(self):
        used = self.utilization
        return {
            'plan': self.plan,
            'window': self.window,
            # Distinct valid positions of the frozen source window (union).
            'expected': self.valid,
            'valid_positions': self.valid,
            # Duplicate footprints count per chunk here, never as proof.
            'scheduled': self.scheduled,
            # Distinct positions proven by ok receipts (union within a source).
            'reported_done': self.proven,
            'proven_positions': self.proven,
            'remaining_positions': self.valid - self.proven,
            # interrupted/bad counts are bookkeeping only: no per-position proof.
            'incomplete_tokens': self.interrupted,
            'pending_chunks': list(self.pending_chunks),
            'done_ratio': None if used is None else str(used),
            # A completion may be promised only when every valid position is proven.
            'state': 'empty' if used is None else ('ready' if used >= 1 else 'waiting'),
        }


@dataclass(frozen=True, slots=True)
class Frame:
    plan: str
    worker: str | None

    @classmethod
    def read(cls, data):
        worker = data.get('worker')
        return cls(key(data['plan']), key(worker) if worker is not None else None)
