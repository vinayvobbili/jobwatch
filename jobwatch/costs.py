"""What a call costs besides the clock: CPU seconds (this process's, and its children's) and the programs it starts.

Wall time grows when the computer is busy with other work; CPU time doesn't, and a program started on a request (a
cold Python at ~1 s of CPU) is what makes a request that should be instant slow. `jobwatch timing --cpu` uses this
for the calls it makes to a server of its own (the calls run one at a time, so what the process spends is the call's).
"""

from __future__ import annotations

import contextlib
import os
import subprocess
import time
from collections.abc import Iterator
from dataclasses import dataclass, field

try:
    import resource
except ImportError:  # Windows has no rusage: children's CPU reads as 0 there
    resource = None


@dataclass
class Cost:
    cpu: float = 0.0                                      # seconds of CPU this process spent (all its threads)
    child_cpu: float = 0.0                                # seconds of CPU the programs it ran and waited for spent
    spawned: list[str] = field(default_factory=list)      # each program started: its command, as `name arg arg`

    @property
    def total(self) -> float:
        return self.cpu + self.child_cpu


def label(argv) -> str:
    """A started program's command as a short line: its name and the first two words after it."""
    parts = [argv] if isinstance(argv, (str, bytes, os.PathLike)) else list(argv)
    parts = [os.fsdecode(p) for p in parts]
    return " ".join([os.path.basename(parts[0]), *parts[1:3]]) if parts else ""


def _children() -> float:
    if resource is None:
        return 0.0
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    return r.ru_utime + r.ru_stime


@contextlib.contextmanager
def watch() -> Iterator[Cost]:
    """The Cost of what runs inside the block, filled in when it ends. Programs started in it are listed whichever
    thread starts them (subprocess.Popen is wrapped while it lasts)."""
    cost = Cost()
    real = subprocess.Popen

    class Counting(real):
        def __init__(self, args, *a, **kw):
            cost.spawned.append(label(args))
            super().__init__(args, *a, **kw)

    cpu, kids = time.process_time(), _children()
    subprocess.Popen = Counting
    try:
        yield cost
    finally:
        subprocess.Popen = real
        cost.cpu = time.process_time() - cpu
        cost.child_cpu = _children() - kids
