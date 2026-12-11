"""Home-battery planner shared by the notebooks (10 onwards).

A plan is one action per half-hour: +1 = charge STEP_KWH, -1 = export STEP_KWH x EFFICIENCY, 0 = hold.
`best_plan` picks the plan that makes the most money according to the prices it is given (a forecast), obeying:
charge before exporting, at most CAPACITY_KWH stored, start and end the day empty, at most one full cycle.
`day_money` then pays for a plan at the prices it is given (the actual prices), in pence.
"""
import numpy as np

CAPACITY_KWH = 10.0
STEP_KWH = 1.25          # 2.5 kW for half an hour
EFFICIENCY = 0.90        # round trip: 1 kWh bought gives 0.9 kWh to export
STEPS = int(CAPACITY_KWH / STEP_KWH)


def best_plan(prices):
    """Dynamic programming over (charges so far, exports so far). Prices in £/MWh; money in pence."""
    T = len(prices)
    NEG = -1e18
    value = np.full((STEPS + 1, STEPS + 1), NEG)
    value[0, 0] = 0.0
    choice = np.zeros((T, STEPS + 1, STEPS + 1), dtype=np.int8)
    for t, p in enumerate(prices):
        buy, sell = STEP_KWH * p / 10, STEP_KWH * EFFICIENCY * p / 10
        new = value.copy()                                   # hold
        act = np.zeros((STEPS + 1, STEPS + 1), dtype=np.int8)
        charge = np.full_like(value, NEG)
        charge[1:, :] = value[:-1, :] - buy                  # (i-1, j) -> (i, j)
        export = np.full_like(value, NEG)
        export[:, 1:] = value[:, :-1] + sell                 # (i, j-1) -> (i, j)
        export[np.triu_indices(STEPS + 1, 1)] = NEG          # j > i would mean exporting what isn't stored
        for a, cand in [(1, charge), (-1, export)]:
            better = cand > new + 1e-9
            new[better], act[better] = cand[better], a
        value, choice[t] = new, act
    _, k = max((value[k, k], k) for k in range(STEPS + 1))   # end empty: charges = exports
    i, j, plan = k, k, np.zeros(T)
    for t in range(T - 1, -1, -1):
        a = choice[t, i, j]
        plan[t] = a
        if a == 1:
            i -= 1
        elif a == -1:
            j -= 1
    return plan


def day_money(plan, actual):
    """(cost, income, profit) in pence for a plan paid at the given prices (£/MWh)."""
    plan, actual = np.asarray(plan), np.asarray(actual)
    cost = (STEP_KWH * actual[plan == 1]).sum() / 10
    income = (STEP_KWH * EFFICIENCY * actual[plan == -1]).sum() / 10
    return cost, income, income - cost


def stored_kwh(plan):
    """Energy in the battery at the end of each half-hour."""
    plan = np.asarray(plan)
    return np.cumsum(np.where(plan == 1, STEP_KWH, np.where(plan == -1, -STEP_KWH, 0.0)))
