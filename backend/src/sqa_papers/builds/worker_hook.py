"""Imported by the worker (``sqa_papers.worker.HANDLER_MODULES``): starts the automatic-build threads
(``builds.auto``) and the position-build thread (``builds.positions``). Nothing else imports this
module."""

from . import auto, positions

auto.start()
positions.start()
