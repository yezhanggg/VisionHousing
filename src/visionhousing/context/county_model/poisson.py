"""The county model's main fit: Poisson regression with a ridge penalty, solved by IRLS in numpy.

Plain-language summary
----------------------
The outcome is a count: homes authorized in a county over the five target
years. A Poisson regression models a count as

    expected count = exp(b0 + b1 x1 + ... + b15 x15) x (H x residents / 1000)

so ``exp(b0 + b . x)`` is the expected rate per 1,000 residents a year. The
second factor is the **offset**: a county with twice the residents is expected
to authorize twice the homes at the same rate. Counties with no permits are
handled as counts (zero is a normal outcome), and large counties weigh as much
as their counts do.

**Scaling.** Each input is turned into a z-score with the mean and standard
deviation of the fit's own training rows (:class:`Scaler`), so a coefficient
reads as "one standard deviation more of this input". An input with no spread
in the training rows gets the value 0.

**Held at the edge.** A straight line keeps going past the values it was fitted
on: the national cycle, for example, has one value per year, so a fit at 2010 has
seen only six of them. So before scaling, every input is clipped to the smallest
and largest value among the fit's training rows (Amendment 1 of the fixed rules).
The training rows are inside that span already, so the fit itself is unchanged;
only a county or a year outside it is read at the edge.

**Ridge penalty.** The fit minimises the Poisson deviance divided by the sum of
the training counts, plus ``penalty / 2`` times the sum of the squared
coefficients (the intercept is not penalised). Dividing by the total count puts
the data and the penalty on one scale, so the grid 0.01 to 100 runs from almost
no shrinkage to strong shrinkage towards the average county. The penalty also
keeps the fit well defined when two inputs carry the same information (the
trend is the five-year rate minus the earlier rate).

**IRLS** (iteratively reweighted least squares) is the textbook way to fit
this: each step solves one weighted, penalised least-squares problem; a step
that does not lower the objective is halved. The objective is strictly convex,
so the answer does not depend on the starting point.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

__all__ = ["PoissonFit", "Scaler", "fit_poisson", "objective"]


@dataclass(frozen=True)
class Scaler:
    """Mean, standard deviation and span (smallest, largest) of each input in the training rows."""

    mean: np.ndarray
    sd: np.ndarray
    lo: np.ndarray
    hi: np.ndarray

    @classmethod
    def of(cls, x: np.ndarray) -> Scaler:
        """Learn the scaling from training rows ``x`` (shape rows x inputs)."""
        mean = x.mean(axis=0)
        sd = x.std(axis=0)
        return cls(mean=mean, sd=np.where(sd > 0, sd, 0.0), lo=x.min(axis=0), hi=x.max(axis=0))

    def apply(self, x: np.ndarray) -> np.ndarray:
        """z-scores of ``x`` held inside the training span; no spread in training gives 0."""
        held = np.clip(np.asarray(x, dtype=float), self.lo, self.hi)
        z = np.zeros_like(held, dtype=float)
        ok = self.sd > 0
        z[:, ok] = (held[:, ok] - self.mean[ok]) / self.sd[ok]
        return z


@dataclass(frozen=True)
class PoissonFit:
    """A fitted ridge-penalised Poisson regression.

    Attributes:
        intercept: ``b0``.
        coef: Coefficients of the scaled inputs, shape (inputs,).
        scaler: The training rows' scaling.
        penalty: The ridge penalty used.
        iterations: IRLS steps taken.
        converged: True when the objective stopped moving before the step limit.
    """

    intercept: float
    coef: np.ndarray
    scaler: Scaler
    penalty: float
    iterations: int
    converged: bool

    def linear(self, x: np.ndarray) -> np.ndarray:
        """``b0 + b . z`` for raw inputs ``x`` (the log of the expected rate)."""
        return self.intercept + self.scaler.apply(x) @ self.coef

    def rate(self, x: np.ndarray) -> np.ndarray:
        """Expected rate per 1,000 residents a year, ``exp(b0 + b . z)``."""
        return np.exp(self.linear(x))

    def contributions(self, x: np.ndarray) -> np.ndarray:
        """Each input's part of the log rate: coefficient x scaled value, shape (rows, inputs)."""
        return self.scaler.apply(x) * self.coef[None, :]


def objective(
    beta: np.ndarray, z: np.ndarray, y: np.ndarray, offset: np.ndarray, penalty: float
) -> float:
    """Poisson deviance / total count + ``penalty / 2 x |coef|^2`` (``beta[0]``: intercept)."""
    eta = z @ beta + offset
    mu = np.exp(eta)
    with np.errstate(divide="ignore", invalid="ignore"):
        term = np.where(y > 0, y * np.log(y / mu), 0.0)
    dev = 2.0 * np.sum(term - (y - mu))
    scale = max(float(y.sum()), 1.0)
    return dev / scale + 0.5 * penalty * float(beta[1:] @ beta[1:])


def fit_poisson(
    x: np.ndarray,
    y: np.ndarray,
    offset: np.ndarray,
    penalty: float,
    *,
    max_iterations: int = 100,
    tolerance: float = 1e-10,
) -> PoissonFit:
    """Fit the ridge-penalised Poisson regression on training rows.

    Args:
        x: Raw inputs, shape (rows, inputs); scaled here with the rows' own mean and sd.
        y: Counts, shape (rows,), at least 0.
        offset: ``log(H x N / 1000)`` per row.
        penalty: The ridge penalty (on the scaled coefficients; intercept free).
        max_iterations: IRLS step limit.
        tolerance: Stop when the objective's relative change falls below this.

    Returns:
        The fit.
    """
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    offset = np.asarray(offset, dtype=float)
    if (y < 0).any() or not np.isfinite(y).all() or not np.isfinite(x).all():
        raise ValueError("Poisson fit needs finite inputs and counts at least 0")
    scaler = Scaler.of(x)
    z = np.column_stack([np.ones(len(y)), scaler.apply(x)])
    k = z.shape[1]
    scale = max(float(y.sum()), 1.0)
    # The objective times total/2 is the negative log-likelihood plus (penalty x total / 4)
    # |coef|^2, so each Newton step uses penalty x total / 2 on the diagonal.
    pen = np.full(k, penalty * scale / 2.0)
    pen[0] = 0.0
    beta = np.zeros(k)
    beta[0] = np.log(max(float(y.sum()), 1e-12) / float(np.exp(offset).sum()))
    obj = objective(beta, z, y, offset, penalty)
    converged = False
    steps = 0
    for _ in range(max_iterations):
        steps += 1
        eta = z @ beta + offset
        mu = np.exp(eta)
        # Newton step on the penalised log-likelihood (IRLS normal equations).
        grad = z.T @ (y - mu) - pen * beta
        hess = (z * mu[:, None]).T @ z + np.diag(pen)
        step = np.linalg.solve(hess, grad)
        t = 1.0
        new = beta + step
        new_obj = objective(new, z, y, offset, penalty)
        while new_obj > obj and t > 1e-8:
            t /= 2.0
            new = beta + t * step
            new_obj = objective(new, z, y, offset, penalty)
        change = abs(obj - new_obj) / max(abs(obj), 1e-12)
        beta, obj = new, new_obj
        if change < tolerance:
            converged = True
            break
    return PoissonFit(
        intercept=float(beta[0]),
        coef=beta[1:].copy(),
        scaler=scaler,
        penalty=float(penalty),
        iterations=steps,
        converged=converged,
    )
