"""AI draft of the hearing brief and story, shown beside the fixed-rule brief.

Plain-language summary
----------------------
An optional AI model drafts a short hearing brief and story from one engine run. A script
then checks every number in the draft against the engine's own text for that run and removes
any sentence with a number the engine did not write. The draft never replaces the fixed-rule
brief and never feeds the estimate. It lives in the ``ask`` package, so it is outside the
engine's code fingerprint, and it exists only when the assistant setting is on.

Modules: :mod:`~visionhousing.ask.brief.draft` (settings, facts, the one model request, the
recorded-reply player), :mod:`~visionhousing.ask.brief.check` (the number check),
:mod:`~visionhousing.ask.brief.routes` (the two web addresses).
"""
