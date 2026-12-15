"""A job's fit as the filters read it, worked out only when a rule asks: filters.rejection takes a fit for two rules,
the place rule (the stored reading of the posting, only for a remote job with a home state) and the last one (the
score), and most jobs are turned away before either. So the filter pass hands each job this instead of a parsed score: a
mapping that reads the stored JSON the first time something is asked of it."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping


class LazyFit(Mapping):
    """The fit `load` gives, called on first use. Counts as a fit (true) for a job that has a score; hand None, not
    this, for a job without one."""

    def __init__(self, load: Callable[[], dict]):
        self._load, self._fit = load, None

    def _get(self) -> dict:
        if self._fit is None:
            self._fit = self._load()
        return self._fit

    def __getitem__(self, key):
        return self._get()[key]

    def __iter__(self) -> Iterator:
        return iter(self._get())

    def __len__(self) -> int:
        return len(self._get())

    def __bool__(self) -> bool:
        return True
