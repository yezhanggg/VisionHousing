"""The national county model: a second opinion on the baseline, never used in the estimate.

Plain-language summary
----------------------
The tool's baseline says how many homes a state is likely to authorize by
permit over five years if nothing changes. This sub-package asks the same
question for every county in the country with a simple, fully tested model,
so a reader can see whether a second, independent method agrees with the
baseline. It is a check. It never replaces the baseline and never feeds a
reform estimate: it lives in the state context layer, behind the import wall,
outside every run fingerprint.

What it does, step by step:

1. :mod:`.panel` reads the Census Building Permits Survey county files
   (1990 to 2025) and the 2020 resident counts, keeps the counties with a
   continuous record and lists every county left out with its reason.
2. :mod:`.features` turns each county's permit history up to an origin year
   (the last year a model may read) into fifteen plain inputs, such as its
   recent rate, its trend and how far it sits below its own peak.
3. Four ways to estimate the next window's rate: a Poisson regression with a
   ridge penalty (:mod:`.poisson`), boosted shallow trees (:mod:`.trees`),
   the shipped fallback rule (mean of the last three years) and the national
   average (both in :mod:`.study`).
4. :mod:`.folds` decides which rows a fit may learn from: only past windows
   whose five target years had all happened, and never the counties being
   tested when a region is held out.
5. :mod:`.ranges` turns each estimate into a likely range from the errors the
   same model made on rows it did not see; :mod:`.measures` checks how often
   such ranges caught the real total, how far the middle missed, and how wide
   the ranges were, overall and by group.
6. :mod:`.growth_types` sorts counties into three growth types (growing,
   steady, shrinking) with K-means; :mod:`.explain` writes the coefficients,
   the importance of each input and partial dependence as sentences.
7. :mod:`.study` runs the whole test; :mod:`.payload` writes the static file
   and the live reply; :mod:`.prereg` refuses a run when the fixed rules have
   changed; :mod:`.commands` is ``visionhousing context county-model``;
   :mod:`.synthetic` writes the small synthetic example the tests use.

Every rule of the test (target, inputs, grids, folds, hold-outs, ranges, the
words that may be said about the result) is fixed in advance in the
``scoring`` block of ``assumptions/context/county_model.yaml``, whose
fingerprint sits in ``assumptions/context/county_model_prereg.yaml``.
Method in full: ``docs/modules/context_county_model.md``.
"""
