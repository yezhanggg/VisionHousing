"""Context indicator builders: one module per source family, all with the same small contract.

Plain-language summary
----------------------
Each module here turns files fetched by script (or a state pack's tables,
read-only) into context table rows. A module named in the indicator registry
(``module: visionhousing.context.indicators.<name>``) exposes one function::

    def build(inputs: BuildInputs, indicators: tuple[str, ...]) -> Rows: ...

``inputs`` (:class:`visionhousing.context.build.BuildInputs`) gives the state,
the download folder, the pack folder, the settings and the registry;
``indicators`` are the registry ids this module must fill. It returns
:class:`visionhousing.context.build.Rows`: plain dictionaries with the columns
in :mod:`visionhousing.context.schema` (state rows only when the state is
``US``). When a source file has not been fetched yet, the module raises
``FileNotFoundError``; the builder then lists its indicators as "not built"
instead of writing anything that could read as zero.

A module never imports from the engine, the reforms or the baseline, and none
of them imports it. Modules: :mod:`.acs` (the one reader of American Community
Survey cells, shared by every context item) and :mod:`.synthetic` (the made-up
Testland example).
"""
