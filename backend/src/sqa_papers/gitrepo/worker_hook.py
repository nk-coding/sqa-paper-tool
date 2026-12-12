"""Imported by the worker (``sqa_papers.worker.HANDLER_MODULES``): registers the git job
handlers and starts the idle-snapshot sweeper. Nothing else imports this module."""

from .jobs import start_sweeper

start_sweeper()
