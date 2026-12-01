"""The Ask assistant's question set: specs, resolver, strict scorer, dry and live runs.

Plain-language summary
----------------------
"Training" the assistant changes no model weights. It means asking a fixed set of test
questions, scoring every answer strictly, fixing what was missed (in the instructions, a
tool, the data, or a scoring pattern when the answer was right), and asking again.

- :mod:`~visionhousing.ask.eval.spec`: the question format (``assumptions/ask/questions/``).
  No expected number is typed by hand: a question points into tool results.
- :mod:`~visionhousing.ask.eval.resolve`: runs a question's truth calls and fills in the
  expected values.
- :mod:`~visionhousing.ask.eval.score`: the strict scorer (all checks must pass; a citation
  that no tool returned is a made-up citation and fails the answer).
- :mod:`~visionhousing.ask.eval.fake_model`: the dry run's scripted model (no key, no
  network).
- :mod:`~visionhousing.ask.eval.run`: dry and live runs, saved transcripts, rescoring.

Command line: ``python -m visionhousing.ask.eval --help``.
"""
