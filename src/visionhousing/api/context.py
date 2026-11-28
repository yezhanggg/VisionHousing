"""The state context layer's API addresses, added to the app with one ``register`` call.

Plain-language summary
----------------------
The context layer (background facts about a state and its counties, never used
in the estimate) keeps its routes in :mod:`visionhousing.context.routes`, inside
its own package, so that a change to them never moves the engine's code
fingerprint. This module only hands them to the app: ``api/app.py`` calls
:func:`register`. Nothing in the engine, the reforms or the baseline imports
this module or the context package (``tests/test_context_contract.py``).
"""

from __future__ import annotations

from visionhousing.context.routes import register

__all__ = ["register"]
