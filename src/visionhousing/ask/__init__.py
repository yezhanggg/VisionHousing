"""The Ask assistant: an optional chat that answers questions from the engine's own results.

Plain-language summary
----------------------
The Ask assistant lets a person type a question ("Why is the ADU range so wide in
Vermont?") and get a short answer in plain words. A language model (a Claude model from
Anthropic, reached over its Messages API) writes the answer, but it may only read the tool's
results through a fixed set of *tools*: small Python functions that call the app's own
addresses in memory and copy what a screen would show. Every number and every cited source
in an answer must come from a tool result in the same chat.

The whole conversation loop runs on the server (:mod:`visionhousing.ask.loop`): the browser
sends the question, the server asks the model, runs the tools the model asks for, hands the
results back, and returns the final answer with the list of steps. The browser never runs a
tool and never sees the key.

The assistant is **off** unless the server was started with ``ANTHROPIC_API_KEY`` in its
environment; then the fixed-rule question box (:mod:`visionhousing.api.answers`) is all a
person sees. It never feeds the estimate: nothing that makes a number imports this package,
and this package and ``assumptions/ask/`` are left out of every run fingerprint and cache
key (:mod:`visionhousing.engine.hashes`), like the state context layer.

Modules: :mod:`~visionhousing.ask.settings` (limits and words from ``assumptions/ask/``),
:mod:`~visionhousing.ask.client` (the model service, standard library only),
:mod:`~visionhousing.ask.fake` (a scripted model for tests), :mod:`~visionhousing.ask.limits`
(rate limit and daily cap), :mod:`~visionhousing.ask.prompt` (what is sent each round),
:mod:`~visionhousing.ask.loop` (the loop), :mod:`~visionhousing.ask.routes` (the two web
addresses), :mod:`visionhousing.ask.tools` (the tool contract and the tools) and
:mod:`~visionhousing.ask.switch` (the assistant setting: off removes every model-backed
address and the chat, whatever the key).
"""
