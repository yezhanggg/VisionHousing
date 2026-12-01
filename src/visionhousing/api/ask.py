"""The Ask assistant's API addresses, added to the app with one ``register`` call.

Plain-language summary
----------------------
The Ask assistant (an optional chat that answers questions only from the engine's own
results, off without a model key) keeps its routes in :mod:`visionhousing.ask.routes`,
inside its own package, so that a change to them never moves the engine's code
fingerprint. This module only hands them to the app: ``api/app.py`` calls
:func:`register`. Nothing in the engine, the reforms or the baseline imports this module
or the ask package (``tests/test_hashes.py``).
"""

from __future__ import annotations

from visionhousing.ask.routes import register

__all__ = ["register"]
