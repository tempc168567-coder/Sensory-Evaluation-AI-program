"""Design matrix generators for discrimination tests.

Triangle / Duo-trio / Tetrad / 2-AFC / 3-AFC.

assignment_table row schema (common fields):
  slot          int   sequential panelist slot number
  sample_ids    list  study_sample_id per cup, in presentation order
  blind_codes   list  3-digit codes per cup
  correct_blind_code  str | None   for tests with a single correct answer
  group_a_codes list | None        for tetrad: blind_codes belonging to sample A
  group_b_codes list | None        for tetrad: blind_codes belonging to sample B
"""
import random
from itertools import cycle, islice
from typing import Any


# All 6 triangle permutations (3-tuple: positions of A, A, B)
_TRIANGLE_PERMS: list[tuple[str, str, str]] = [
    ("A", "A", "B"),
    ("A", "B", "A"),
    ("B", "A", "A"),
    ("A", "B", "B"),
    ("B", "A", "B"),
    ("B", "B", "A"),
]


def _generate_blind_codes(n: int, exclude: set[int] | None = None) -> list[int]:
    """Generate n unique 3-digit blind codes (100-999)."""
    exclude = exclude or set()
    pool = list(range(100, 1000))
    random.shuffle(pool)
    result: list[int] = []
    for code in pool:
        if code not in exclude:
            result.append(code)
            exclude.add(code)
        if len(result) == n:
            break
    return result


def generate_triangle_matrix(
    n_panelists: int,
    sample_pair: list[str],  # [study_sample_id_A, study_sample_id_B]
    random_seed: int | None = None,
) -> dict[str, Any]:
    """
    Generate a balanced triangle design matrix.

    Returns the assignment_table and parameters dict to store in design_matrices.
    """
    if random_seed is not None:
        random.seed(random_seed)

    sid_a, sid_b = sample_pair[0], sample_pair[1]

    # Cycle through all 6 permutations to balance across panelists
    perm_cycle = cycle(_TRIANGLE_PERMS)
    perms = list(islice(perm_cycle, n_panelists))

    assignment_table: list[dict[str, Any]] = []
    for slot, perm in enumerate(perms, start=1):
        codes = _generate_blind_codes(3)
        order_samples = [
            sid_a if pos == "A" else sid_b
            for pos in perm
        ]
        assignment_table.append({
            "slot": slot,
            "panelist_id": None,  # filled when panelist is assigned
            "order": list(perm),   # ["A","B","A"] etc.
            "sample_ids": order_samples,
            "blind_codes": codes,
            "odd_position": perm.index("B") + 1,  # 1-indexed correct position
        })

    parameters = {
        "n_panelists": n_panelists,
        "sample_pair": sample_pair,
        "random_seed": random_seed,
        "n_permutations_used": len(_TRIANGLE_PERMS),
    }
    return {"parameters": parameters, "assignment_table": assignment_table}


# ── Duo-trio ──────────────────────────────────────────────────────────────────
# 3 cups: position 1 = reference (labeled), positions 2-3 = two test cups.
# One test cup matches the reference; panelist must identify it.
# Balanced mode: half the trials use A as reference, half use B.
# correct_blind_code = blind code of the test cup that matches the reference.

_DUO_TRIO_REFERENCE_CYCLE = ["A", "B", "A", "B", "B", "A"]  # balanced sequence


def generate_duo_trio_matrix(
    n_panelists: int,
    sample_pair: list[str],   # [study_sample_id_A, study_sample_id_B]
    balanced: bool = True,
    random_seed: int | None = None,
) -> dict[str, Any]:
    if random_seed is not None:
        random.seed(random_seed)

    sid_a, sid_b = sample_pair[0], sample_pair[1]
    ref_cycle = cycle(_DUO_TRIO_REFERENCE_CYCLE) if balanced else cycle(["A"])

    assignment_table: list[dict[str, Any]] = []
    for slot in range(1, n_panelists + 1):
        ref_label = next(ref_cycle)
        # Cup 1 = reference; cups 2,3 = one matching + one non-matching (random order)
        if ref_label == "A":
            ref_sid = sid_a
            test_pair = [sid_a, sid_b]  # one A (matches ref) + one B
        else:
            ref_sid = sid_b
            test_pair = [sid_b, sid_a]  # one B (matches ref) + one A

        random.shuffle(test_pair)  # randomise which test cup is on left/right
        codes = _generate_blind_codes(3)

        # test cups are at positions 2 and 3 (0-index 1 and 2 in codes list)
        matching_idx = test_pair.index(ref_sid)  # index within test_pair
        correct_blind_code = str(codes[1 + matching_idx])  # offset by 1 for reference cup

        assignment_table.append({
            "slot": slot,
            "panelist_id": None,
            "reference_label": ref_label,
            "reference_sample_id": ref_sid,
            "sample_ids": [ref_sid] + test_pair,   # position 1=ref, 2-3=test
            "blind_codes": codes,
            "correct_blind_code": correct_blind_code,
            "group_a_codes": None,
            "group_b_codes": None,
        })

    parameters = {
        "n_panelists": n_panelists,
        "sample_pair": sample_pair,
        "balanced": balanced,
        "random_seed": random_seed,
    }
    return {"parameters": parameters, "assignment_table": assignment_table}


# ── Tetrad ────────────────────────────────────────────────────────────────────
# 4 cups: 2×A and 2×B in random order.
# Panelist groups into two pairs; correct = (A,A) and (B,B).
# Response: json_value = {"group1": ["code1","code2"], "group2": ["code3","code4"]}
# Scored correct if both cups in one group belong to sample A (or both to B).

def generate_tetrad_matrix(
    n_panelists: int,
    sample_pair: list[str],
    random_seed: int | None = None,
) -> dict[str, Any]:
    if random_seed is not None:
        random.seed(random_seed)

    sid_a, sid_b = sample_pair[0], sample_pair[1]

    assignment_table: list[dict[str, Any]] = []
    for slot in range(1, n_panelists + 1):
        order = [sid_a, sid_a, sid_b, sid_b]
        random.shuffle(order)
        codes = _generate_blind_codes(4)

        group_a_codes = [str(codes[i]) for i, sid in enumerate(order) if sid == sid_a]
        group_b_codes = [str(codes[i]) for i, sid in enumerate(order) if sid == sid_b]

        assignment_table.append({
            "slot": slot,
            "panelist_id": None,
            "sample_ids": order,
            "blind_codes": codes,
            "correct_blind_code": None,   # tetrad uses grouping, not single code
            "group_a_codes": group_a_codes,
            "group_b_codes": group_b_codes,
        })

    parameters = {
        "n_panelists": n_panelists,
        "sample_pair": sample_pair,
        "random_seed": random_seed,
    }
    return {"parameters": parameters, "assignment_table": assignment_table}


# ── 2-AFC ─────────────────────────────────────────────────────────────────────
# 2 cups: one from each sample.
# Panelist identifies which cup is stronger on the specified criterion.
# By convention, sample A is the "target" (has more of the criterion attribute).
# correct_blind_code = blind code of sample A.

def generate_two_afc_matrix(
    n_panelists: int,
    sample_pair: list[str],   # [study_sample_id_target, study_sample_id_reference]
    random_seed: int | None = None,
) -> dict[str, Any]:
    if random_seed is not None:
        random.seed(random_seed)

    sid_target, sid_ref = sample_pair[0], sample_pair[1]

    assignment_table: list[dict[str, Any]] = []
    for slot in range(1, n_panelists + 1):
        order = [sid_target, sid_ref]
        random.shuffle(order)
        codes = _generate_blind_codes(2)

        target_idx = order.index(sid_target)
        correct_blind_code = str(codes[target_idx])

        assignment_table.append({
            "slot": slot,
            "panelist_id": None,
            "sample_ids": order,
            "blind_codes": codes,
            "correct_blind_code": correct_blind_code,
            "group_a_codes": None,
            "group_b_codes": None,
        })

    parameters = {
        "n_panelists": n_panelists,
        "sample_pair": sample_pair,
        "target_sample": "A",
        "random_seed": random_seed,
    }
    return {"parameters": parameters, "assignment_table": assignment_table}


# ── 3-AFC ─────────────────────────────────────────────────────────────────────
# Same structure as triangle (2×A + 1×B or 1×A + 2×B in balanced rotation)
# but the panelist uses a directional criterion ("which is sweetest?").
# correct_blind_code = blind code of the odd (minority) sample.

_THREE_AFC_PERMS = _TRIANGLE_PERMS  # reuse triangle permutation cycle


def generate_three_afc_matrix(
    n_panelists: int,
    sample_pair: list[str],
    random_seed: int | None = None,
) -> dict[str, Any]:
    """3-AFC uses the same balanced permutation as triangle but with direction."""
    if random_seed is not None:
        random.seed(random_seed)

    sid_a, sid_b = sample_pair[0], sample_pair[1]
    perm_cycle = cycle(_THREE_AFC_PERMS)
    perms = list(islice(perm_cycle, n_panelists))

    assignment_table: list[dict[str, Any]] = []
    for slot, perm in enumerate(perms, start=1):
        codes = _generate_blind_codes(3)
        order_samples = [sid_a if pos == "A" else sid_b for pos in perm]
        assignment_table.append({
            "slot": slot,
            "panelist_id": None,
            "order": list(perm),
            "sample_ids": order_samples,
            "blind_codes": codes,
            "odd_position": perm.index("B") + 1,
            "correct_blind_code": str(codes[perm.index("B")]),
            "group_a_codes": None,
            "group_b_codes": None,
        })

    parameters = {
        "n_panelists": n_panelists,
        "sample_pair": sample_pair,
        "random_seed": random_seed,
    }
    return {"parameters": parameters, "assignment_table": assignment_table}
