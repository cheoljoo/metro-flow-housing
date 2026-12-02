"""Spread the slow fits over processes. The results are the same as computing them one after another."""

import multiprocessing
import os
from concurrent.futures import ProcessPoolExecutor

_cases = None


def workers():
    """WORKERS from the environment, else a quarter of the processors, at most 32: the machine is shared. 1 = no pool."""
    asked = os.environ.get("WORKERS")
    return max(1, int(asked) if asked else min(32, (os.cpu_count() or 1) // 4))


def _start(cases):
    global _cases
    from threadpoolctl import threadpool_limits

    _cases = cases
    threadpool_limits(1)  # one processor per process: the processes are the parallelism


def _boost(job):
    h, t = job
    return job, _cases[h].boosted(t)


def _correlate(job):
    from . import analysis

    h, panel = job
    return h, analysis.correlations(panel, _cases[h])


def pool(cases):
    """A pool whose processes each hold {horizon: Cases}. 'spawn': a forked copy of a threaded library can hang."""
    return ProcessPoolExecutor(workers(), mp_context=multiprocessing.get_context("spawn"), initializer=_start, initargs=(cases,))


def fit_boosted(cases):
    """Fill the boosted forecast of every month of every horizon in cases ({horizon: Cases})."""
    jobs = [(h, t) for h, c in cases.items() for t in c.x]
    if workers() == 1:
        return
    with pool(cases) as running:
        for (h, t), values in running.map(_boost, jobs):
            cases[h].boost_made[t] = values


def correlations(panel, cases):
    """{horizon: analysis.correlations}."""
    if workers() == 1:
        from . import analysis

        return {h: analysis.correlations(panel, c) for h, c in cases.items()}
    with pool(cases) as running:
        return dict(running.map(_correlate, [(h, panel) for h in cases]))
