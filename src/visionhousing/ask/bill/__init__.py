"""Score a bill: an AI proposes which engine levers a bill matches; a script checks the quotes.

Plain-language summary
----------------------
A reader picks a bill from an official legislature page, or pastes its text. Four steps:

1. **Text.** :mod:`~visionhousing.ask.bill.fetch` reads the page from the official site only
   (fixed hosts and paths, robots verdicts recorded, at least one request a second per host,
   a generic user agent) and :mod:`~visionhousing.ask.bill.text` turns it into plain text,
   leaving out words a bill strikes out.
2. **Proposal.** :mod:`~visionhousing.ask.bill.propose` sends the text and the fixed list of
   levers to the Ask assistant's model in one request. The model must answer through one
   reply form (strict JSON): for each lever it thinks a provision matches, the lever id and
   a passage copied word for word from the bill.
3. **Check.** :mod:`~visionhousing.ask.bill.check` validates the reply's shape and then looks
   for every quoted passage in the bill text (white space and typographic marks normalised,
   nothing else). A proposal whose quote is not found is dropped and shown as "not
   checked". A lever's number (homes per lot, a fee cut in percent, ...) is used only when
   that number is written inside the checked quote and lies within the lever's bounds.
4. **Run.** The reader sees each lever with the bill's own words and confirms or unticks
   it. :func:`~visionhousing.ask.bill.check.build_scenario` turns the confirmed levers into
   the engine's usual reforms and ledger overrides; the web page then runs them through the
   app's usual addresses, so the result is the normal likely range by county.

The AI never produces a number about housing: every number on screen comes from the engine.
Levers, sources, limits and words live in ``assumptions/ask/bill_score.yaml``
(:mod:`~visionhousing.ask.bill.settings`). The web addresses are in
:mod:`~visionhousing.ask.bill.routes`. Like the rest of the Ask package, nothing here is in
the engine's code fingerprint.
"""
