"""The Ask assistant's tools: one module per group, plus the shared envelope and registry.

Plain-language summary
----------------------
A tool is a small function the model may ask the server to run. It reads one of the app's
own addresses in memory (exactly the JSON a screen reads) and copies the records it finds
into one fixed result shape, the *envelope* (:mod:`visionhousing.ask.tools.envelope`). The
words the model sees (name, description, input) live in ``assumptions/ask/tools.yaml``;
:mod:`visionhousing.ask.tools.registry` pairs them with the functions. No tool works out a
number.
"""
