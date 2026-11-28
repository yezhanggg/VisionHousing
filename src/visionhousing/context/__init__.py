"""The state context layer: background facts about a state and its counties, never in the estimate.

Plain-language summary
----------------------
Beside the estimate, a reader often wants general facts about a place: who
moves in and out, jobs at large firms, home-purchase loans for investment
properties and second homes, prices, rents and growth, sun and shade. This
package holds those facts as records, one click behind the decision screens.

It is walled off from the model. No engine, reform, baseline, sensitivity,
ledger, pro-forma, validation, law, feature or pack-building module imports it
(``tests/test_context_contract.py`` walks their syntax trees and their
import-time closure), and its code and settings (``assumptions/context/``) are
left out of every run fingerprint and cache stamp (``engine/hashes.py``). The
layer may read finished results; nothing flows back.

Modules: :mod:`.schema` (the contract), :mod:`.records`, :mod:`.store` (the
sidecar ``data/context/<ST>/`` and the read-only loader), :mod:`.build`,
:mod:`.indicators` (one builder per source family), :mod:`.wording` (banned
words), :mod:`.patterns`, :mod:`.static` (the static-site files),
:mod:`.routes` and :mod:`.commands`. The words "state context" in this
package mean this layer; the engine's ``StateContext`` is the run context.
"""
