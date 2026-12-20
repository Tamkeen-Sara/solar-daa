"""Synthetic Stage B tables, used until evaluate() from Stage D exists.

Every output built from these tables must be labelled synthetic. Real tables
come from evaluate() through the same plan_year signature.
"""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np

Table = dict[int, dict[int, float]]

SYNTHETIC_LABEL = "synthetic"


def cap_grid(demand_kwh: float, step: int = 5, low_fraction: float = 0.4) -> list[int]:
    """Integer caps from round(low_fraction * D) to round(D) in steps of `step` units.

    round(D) is always included as the last cap.
    """
    d = int(round(demand_kwh))
    lo = int(round(low_fraction * demand_kwh))
    caps = list(range(lo, d + 1, step))
    if not caps or caps[-1] != d:
        caps.append(d)
    return caps


def synthetic_tables(monthly_demand: Mapping[int, float], cost_30pct_rs: float = 3000.0,
                     step: int = 5) -> tuple[Table, Table, Table]:
    """Build (gamma, exports, imports) from monthly demand D_m in kWh.

    imports[m][u] = u, exports[m][u] = 0 and
    gamma[m][u] = cost_30pct_rs * ((D_m - u) / (0.3 * D_m))**2 in Rs,
    so a 30 percent cut costs exactly cost_30pct_rs.
    """
    if cost_30pct_rs < 0:
        raise ValueError("cost_30pct_rs must be non-negative.")
    gamma: Table = {}
    exports: Table = {}
    imports: Table = {}
    for m, d in monthly_demand.items():
        if d < 0 or not np.isfinite(d):
            raise ValueError(f"Month {m}: demand must be finite and non-negative, got {d}.")
        caps = cap_grid(d, step)
        gamma[m] = {}
        exports[m] = {}
        imports[m] = {}
        for u in caps:
            if d > 0:
                cut = max(0.0, d - u) / (0.3 * d)
                g = cost_30pct_rs * cut * cut
            else:
                g = 0.0
            gamma[m][u] = float(g)
            exports[m][u] = 0.0
            imports[m][u] = float(u)
    return gamma, exports, imports
