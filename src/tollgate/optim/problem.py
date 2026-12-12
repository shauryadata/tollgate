"""The routing problem: maximize mean quality subject to a mean-cost budget.

    maximize    (1/N) sum_ij q_ij x_ij
    subject to  sum_j x_ij = 1                    for every query i
                (1/N) sum_ij c_ij x_ij <= B
                (1/N) sum_i x_ij <= s_j           for every model j (optional caps)
                x_ij >= 0

Costs are around 1e-5 to 1e-2 dollars, which makes prices in raw dollars large (hundreds to
thousands) and step sizes awkward. Internally every cost is divided by `unit`, the mean cost of a
reference model, so the budget becomes a fraction b of that model's cost and prices are of order one.
A price in normalized units converts to quality per dollar as lam / unit.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy import sparse
from scipy.optimize import linprog

FEAS_TOL = 1e-9


class InfeasibleError(ValueError):
    """The budget or the caps leave no feasible plan."""


@dataclass
class RoutingProblem:
    Q: np.ndarray
    C: np.ndarray
    budget: float
    caps: np.ndarray | None = None
    reference: int = 0
    names: tuple[str, ...] | None = None
    unit: float | None = None
    _min_cost: float | None = field(default=None, repr=False)

    def __post_init__(self):
        self.Q = np.asarray(self.Q, float)
        self.C = np.asarray(self.C, float)
        if self.Q.ndim != 2 or self.Q.shape != self.C.shape:
            raise ValueError(f"Q and C must be matching 2-D arrays, got {self.Q.shape} and {self.C.shape}")
        if not (np.isfinite(self.Q).all() and np.isfinite(self.C).all()):
            raise ValueError("Q and C must be finite")
        if (self.C <= 0).any():
            raise ValueError("every cost must be positive")
        if self.caps is not None:
            self.caps = np.asarray(self.caps, float)
            if self.caps.shape != (self.M,) or (self.caps < 0).any():
                raise ValueError("caps must be one non-negative share per model")
        if self.unit is None:
            self.unit = float(self.C[:, self.reference].mean())

    @classmethod
    def from_fraction(cls, Q, C, fraction: float, reference: int, caps=None, names=None) -> RoutingProblem:
        """Budget given as a fraction of the reference model's mean cost."""
        C = np.asarray(C, float)
        return cls(Q, C, fraction * float(C[:, reference].mean()), caps, reference, names)

    @property
    def N(self) -> int:
        return self.Q.shape[0]

    @property
    def M(self) -> int:
        return self.Q.shape[1]

    @property
    def Cn(self) -> np.ndarray:
        """Costs in units of the reference model's mean cost."""
        return self.C / self.unit

    @property
    def b(self) -> float:
        """Budget in normalized units (a fraction of the reference model's mean cost)."""
        return self.budget / self.unit

    def price_raw(self, lam: float) -> float:
        """Normalized price to quality per dollar of mean budget."""
        return lam / self.unit

    def objective(self, x: np.ndarray) -> float:
        return float((self.Q * x).sum() / self.N)

    def mean_cost(self, x: np.ndarray) -> float:
        """Mean cost in dollars."""
        return float((self.C * x).sum() / self.N)

    def shares(self, x: np.ndarray) -> np.ndarray:
        return x.sum(0) / self.N

    def min_mean_cost(self) -> float:
        """Cheapest possible mean cost in dollars, respecting the caps if there are any."""
        if self._min_cost is None:
            if self.caps is None:
                self._min_cost = float(self.C.min(1).mean())
            else:
                n, m = self.N, self.M
                res = linprog(self.Cn.ravel() / n,
                              A_ub=sparse.kron(np.ones((1, n)), sparse.eye(m), format="csr") / n, b_ub=self.caps,
                              A_eq=sparse.kron(sparse.eye(n), np.ones((1, m)), format="csr"), b_eq=np.ones(n),
                              bounds=(0, None), method="highs")
                self._min_cost = float(res.fun * self.unit) if res.status == 0 else np.inf
        return self._min_cost

    def check(self) -> None:
        """Raise InfeasibleError with the reason if no plan satisfies the constraints."""
        if self.caps is not None and self.caps.sum() < 1 - FEAS_TOL:
            raise InfeasibleError(
                f"the traffic caps add up to {self.caps.sum():.4f} of the traffic, but every query needs a model, "
                "so the caps must add up to at least 1")
        floor = self.min_mean_cost()
        if self.budget < floor * (1 - FEAS_TOL):
            where = " that respects the caps" if self.caps is not None else ""
            raise InfeasibleError(
                f"the budget of ${self.budget:.6g} per query is below the cheapest possible plan{where}, "
                f"which costs ${floor:.6g} per query (every query sent to its cheapest allowed model)")


@dataclass
class Solution:
    """A plan and its prices. Prices are in normalized units unless the name ends in _raw."""

    x: np.ndarray
    objective: float
    mean_cost: float
    lam: float
    solver: str
    seconds: float
    mu: np.ndarray | None = None
    v: np.ndarray | None = None
    reduced: np.ndarray | None = None
    info: dict = field(default_factory=dict)

    def lam_raw(self, problem: RoutingProblem) -> float:
        return problem.price_raw(self.lam)

    def split_queries(self, tol: float = 1e-9) -> np.ndarray:
        return np.where((self.x > tol).sum(1) > 1)[0]
