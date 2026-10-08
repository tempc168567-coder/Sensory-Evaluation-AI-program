"""Design matrix generator unit tests — pure functions, no DB required."""
import pytest

from api.modules.studies.design_matrix import (
    generate_bibd_matrix,
    generate_complete_block_matrix,
    generate_duo_trio_matrix,
    generate_paired_comparison_matrix,
    generate_random_qda_matrix,
    generate_tetrad_matrix,
    generate_three_afc_matrix,
    generate_triangle_matrix,
    generate_two_afc_matrix,
    generate_williams_matrix,
)

PAIR = ["sample-A", "sample-B"]
SAMPLES_4 = ["s1", "s2", "s3", "s4"]
SAMPLES_5 = ["s1", "s2", "s3", "s4", "s5"]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _slot_count(result, n):
    assert len(result["assignment_table"]) == n

def _blind_codes_unique_per_row(result):
    for row in result["assignment_table"]:
        codes = row["blind_codes"]
        assert len(codes) == len(set(codes)), f"Duplicate codes in slot {row['slot']}"

def _codes_in_range(result):
    for row in result["assignment_table"]:
        for code in row["blind_codes"]:
            assert 100 <= code <= 999, f"Code {code} out of 3-digit range"


# ---------------------------------------------------------------------------
# Triangle
# ---------------------------------------------------------------------------

class TestTriangleMatrix:
    def test_row_count(self):
        r = generate_triangle_matrix(12, PAIR, random_seed=42)
        _slot_count(r, 12)

    def test_three_cups_per_row(self):
        r = generate_triangle_matrix(6, PAIR, random_seed=1)
        for row in r["assignment_table"]:
            assert len(row["sample_ids"]) == 3
            assert len(row["blind_codes"]) == 3

    def test_balanced_permutations(self):
        # 6 slots should cycle through all 6 permutations exactly once
        r = generate_triangle_matrix(6, PAIR, random_seed=1)
        orders = [tuple(row["order"]) for row in r["assignment_table"]]
        assert len(set(orders)) == 6

    def test_sample_composition(self):
        # Each row must have 2 of one sample and 1 of the other
        r = generate_triangle_matrix(6, PAIR, random_seed=7)
        for row in r["assignment_table"]:
            counts = {sid: row["sample_ids"].count(sid) for sid in PAIR}
            assert sorted(counts.values()) == [1, 2]

    def test_blind_codes_unique_per_row(self):
        r = generate_triangle_matrix(6, PAIR, random_seed=3)
        _blind_codes_unique_per_row(r)

    def test_codes_in_3digit_range(self):
        r = generate_triangle_matrix(6, PAIR, random_seed=3)
        _codes_in_range(r)

    def test_odd_position_in_range(self):
        r = generate_triangle_matrix(6, PAIR, random_seed=5)
        for row in r["assignment_table"]:
            assert 1 <= row["odd_position"] <= 3

    def test_deterministic_with_seed(self):
        r1 = generate_triangle_matrix(6, PAIR, random_seed=99)
        r2 = generate_triangle_matrix(6, PAIR, random_seed=99)
        assert r1["assignment_table"] == r2["assignment_table"]

    def test_parameters_stored(self):
        r = generate_triangle_matrix(6, PAIR, random_seed=1)
        assert r["parameters"]["n_panelists"] == 6
        assert r["parameters"]["sample_pair"] == PAIR


# ---------------------------------------------------------------------------
# Duo-trio
# ---------------------------------------------------------------------------

class TestDuoTrioMatrix:
    def test_row_count(self):
        r = generate_duo_trio_matrix(8, PAIR, random_seed=1)
        _slot_count(r, 8)

    def test_three_cups_per_row(self):
        r = generate_duo_trio_matrix(6, PAIR, random_seed=1)
        for row in r["assignment_table"]:
            assert len(row["sample_ids"]) == 3

    def test_balanced_references(self):
        r = generate_duo_trio_matrix(6, PAIR, balanced=True, random_seed=1)
        refs = [row["reference_label"] for row in r["assignment_table"]]
        assert refs.count("A") == refs.count("B")

    def test_correct_blind_code_present(self):
        r = generate_duo_trio_matrix(6, PAIR, random_seed=1)
        for row in r["assignment_table"]:
            assert row["correct_blind_code"] is not None
            assert row["correct_blind_code"] in [str(c) for c in row["blind_codes"]]

    def test_blind_codes_unique_per_row(self):
        r = generate_duo_trio_matrix(6, PAIR, random_seed=2)
        _blind_codes_unique_per_row(r)

    def test_deterministic_with_seed(self):
        r1 = generate_duo_trio_matrix(6, PAIR, random_seed=77)
        r2 = generate_duo_trio_matrix(6, PAIR, random_seed=77)
        assert r1["assignment_table"] == r2["assignment_table"]


# ---------------------------------------------------------------------------
# Tetrad
# ---------------------------------------------------------------------------

class TestTetradMatrix:
    def test_row_count(self):
        r = generate_tetrad_matrix(10, PAIR, random_seed=1)
        _slot_count(r, 10)

    def test_four_cups_per_row(self):
        r = generate_tetrad_matrix(6, PAIR, random_seed=1)
        for row in r["assignment_table"]:
            assert len(row["sample_ids"]) == 4

    def test_two_of_each_sample(self):
        r = generate_tetrad_matrix(6, PAIR, random_seed=1)
        for row in r["assignment_table"]:
            assert row["sample_ids"].count(PAIR[0]) == 2
            assert row["sample_ids"].count(PAIR[1]) == 2

    def test_group_codes_populated(self):
        r = generate_tetrad_matrix(6, PAIR, random_seed=2)
        for row in r["assignment_table"]:
            assert len(row["group_a_codes"]) == 2
            assert len(row["group_b_codes"]) == 2

    def test_group_codes_disjoint(self):
        r = generate_tetrad_matrix(6, PAIR, random_seed=3)
        for row in r["assignment_table"]:
            assert set(row["group_a_codes"]).isdisjoint(set(row["group_b_codes"]))

    def test_correct_blind_code_is_none(self):
        r = generate_tetrad_matrix(6, PAIR, random_seed=1)
        for row in r["assignment_table"]:
            assert row["correct_blind_code"] is None


# ---------------------------------------------------------------------------
# 2-AFC
# ---------------------------------------------------------------------------

class TestTwoAfcMatrix:
    def test_row_count(self):
        r = generate_two_afc_matrix(8, PAIR, random_seed=1)
        _slot_count(r, 8)

    def test_two_cups_per_row(self):
        r = generate_two_afc_matrix(6, PAIR, random_seed=1)
        for row in r["assignment_table"]:
            assert len(row["sample_ids"]) == 2

    def test_correct_blind_code_is_target(self):
        r = generate_two_afc_matrix(10, PAIR, random_seed=4)
        for row in r["assignment_table"]:
            target_idx = row["sample_ids"].index(PAIR[0])
            assert row["correct_blind_code"] == str(row["blind_codes"][target_idx])

    def test_blind_codes_unique_per_row(self):
        r = generate_two_afc_matrix(6, PAIR, random_seed=5)
        _blind_codes_unique_per_row(r)

    def test_both_samples_present(self):
        r = generate_two_afc_matrix(6, PAIR, random_seed=1)
        for row in r["assignment_table"]:
            assert set(row["sample_ids"]) == set(PAIR)


# ---------------------------------------------------------------------------
# 3-AFC
# ---------------------------------------------------------------------------

class TestThreeAfcMatrix:
    def test_row_count(self):
        r = generate_three_afc_matrix(6, PAIR, random_seed=1)
        _slot_count(r, 6)

    def test_three_cups_per_row(self):
        r = generate_three_afc_matrix(6, PAIR, random_seed=1)
        for row in r["assignment_table"]:
            assert len(row["sample_ids"]) == 3

    def test_correct_blind_code_is_one_of_the_codes(self):
        r = generate_three_afc_matrix(6, PAIR, random_seed=1)
        for row in r["assignment_table"]:
            assert row["correct_blind_code"] in [str(c) for c in row["blind_codes"]]

    def test_blind_codes_unique_per_row(self):
        r = generate_three_afc_matrix(6, PAIR, random_seed=6)
        _blind_codes_unique_per_row(r)


# ---------------------------------------------------------------------------
# Paired comparison
# ---------------------------------------------------------------------------

class TestPairedComparisonMatrix:
    def test_row_count(self):
        r = generate_paired_comparison_matrix(8, PAIR, random_seed=1)
        _slot_count(r, 8)

    def test_two_cups_per_row(self):
        r = generate_paired_comparison_matrix(6, PAIR, random_seed=1)
        for row in r["assignment_table"]:
            assert len(row["sample_ids"]) == 2

    def test_counterbalanced_ab_ba(self):
        r = generate_paired_comparison_matrix(6, PAIR, random_seed=1)
        orders = [tuple(row["order"]) for row in r["assignment_table"]]
        ab_count = orders.count(("A", "B"))
        ba_count = orders.count(("B", "A"))
        assert ab_count == ba_count

    def test_correct_blind_code_is_sample_a(self):
        r = generate_paired_comparison_matrix(10, PAIR, random_seed=2)
        for row in r["assignment_table"]:
            a_idx = row["sample_ids"].index(PAIR[0])
            assert row["correct_blind_code"] == str(row["blind_codes"][a_idx])

    def test_both_samples_present(self):
        r = generate_paired_comparison_matrix(6, PAIR, random_seed=1)
        for row in r["assignment_table"]:
            assert set(row["sample_ids"]) == set(PAIR)


# ---------------------------------------------------------------------------
# Complete block (QDA)
# ---------------------------------------------------------------------------

class TestCompleteBlockMatrix:
    def test_row_count(self):
        r = generate_complete_block_matrix(10, SAMPLES_4, random_seed=1)
        _slot_count(r, 10)

    def test_all_samples_per_row(self):
        r = generate_complete_block_matrix(8, SAMPLES_4, random_seed=1)
        for row in r["assignment_table"]:
            assert set(row["sample_ids"]) == set(SAMPLES_4)

    def test_blind_codes_count_matches_samples(self):
        r = generate_complete_block_matrix(6, SAMPLES_4, random_seed=1)
        for row in r["assignment_table"]:
            assert len(row["blind_codes"]) == len(SAMPLES_4)

    def test_blind_codes_unique_per_row(self):
        r = generate_complete_block_matrix(6, SAMPLES_4, random_seed=2)
        _blind_codes_unique_per_row(r)

    def test_cyclic_positions_balanced(self):
        # With n_panelists == n_samples, each sample should appear in each position once
        r = generate_complete_block_matrix(4, SAMPLES_4, random_seed=3)
        for pos in range(4):
            samples_at_pos = [row["sample_ids"][pos] for row in r["assignment_table"]]
            assert len(set(samples_at_pos)) == 4

    def test_correct_blind_code_is_none(self):
        r = generate_complete_block_matrix(6, SAMPLES_4, random_seed=1)
        for row in r["assignment_table"]:
            assert row["correct_blind_code"] is None


# ---------------------------------------------------------------------------
# Williams Latin Square (QDA)
# ---------------------------------------------------------------------------

class TestWilliamsMatrix:
    def test_row_count(self):
        r = generate_williams_matrix(10, SAMPLES_4, random_seed=1)
        _slot_count(r, 10)

    def test_all_samples_per_row(self):
        r = generate_williams_matrix(8, SAMPLES_4, random_seed=1)
        for row in r["assignment_table"]:
            assert set(row["sample_ids"]) == set(SAMPLES_4)

    def test_k_even_has_k_square_rows(self):
        r = generate_williams_matrix(4, SAMPLES_4, random_seed=1)
        assert r["parameters"]["n_square_rows"] == 4

    def test_k_odd_has_2k_square_rows(self):
        r = generate_williams_matrix(5, SAMPLES_5, random_seed=1)
        assert r["parameters"]["n_square_rows"] == 10  # 2*5

    def test_each_sample_appears_in_each_position(self):
        # Williams square guarantees this for one full cycle (k rows)
        r = generate_williams_matrix(4, SAMPLES_4, random_seed=1)
        for pos in range(4):
            samples_at_pos = [row["sample_ids"][pos] for row in r["assignment_table"]]
            assert set(samples_at_pos) == set(SAMPLES_4)

    def test_blind_codes_unique_per_row(self):
        r = generate_williams_matrix(8, SAMPLES_4, random_seed=5)
        _blind_codes_unique_per_row(r)

    def test_deterministic_with_seed(self):
        r1 = generate_williams_matrix(8, SAMPLES_4, random_seed=10)
        r2 = generate_williams_matrix(8, SAMPLES_4, random_seed=10)
        assert r1["assignment_table"] == r2["assignment_table"]


# ---------------------------------------------------------------------------
# Balanced Incomplete Block Design (BIBD)
# ---------------------------------------------------------------------------

class TestBibdMatrix:
    def test_row_count(self):
        r = generate_bibd_matrix(10, SAMPLES_4, n_per_session=2, random_seed=1)
        _slot_count(r, 10)

    def test_n_per_session_cups_per_row(self):
        r = generate_bibd_matrix(12, SAMPLES_4, n_per_session=2, random_seed=1)
        for row in r["assignment_table"]:
            assert len(row["sample_ids"]) == 2
            assert len(row["blind_codes"]) == 2

    def test_no_repeated_sample_in_row(self):
        r = generate_bibd_matrix(12, SAMPLES_4, n_per_session=2, random_seed=1)
        for row in r["assignment_table"]:
            assert len(set(row["sample_ids"])) == 2

    def test_n_per_session_ge_k_raises(self):
        with pytest.raises(ValueError):
            generate_bibd_matrix(10, SAMPLES_4, n_per_session=4, random_seed=1)

    def test_n_per_session_lt_2_raises(self):
        with pytest.raises(ValueError):
            generate_bibd_matrix(10, SAMPLES_4, n_per_session=1, random_seed=1)

    def test_n_blocks_available_in_params(self):
        # C(4,2) = 6 blocks
        r = generate_bibd_matrix(6, SAMPLES_4, n_per_session=2, random_seed=1)
        assert r["parameters"]["n_blocks_available"] == 6

    def test_blind_codes_unique_per_row(self):
        r = generate_bibd_matrix(12, SAMPLES_4, n_per_session=2, random_seed=3)
        _blind_codes_unique_per_row(r)

    def test_deterministic_with_seed(self):
        r1 = generate_bibd_matrix(6, SAMPLES_4, n_per_session=2, random_seed=55)
        r2 = generate_bibd_matrix(6, SAMPLES_4, n_per_session=2, random_seed=55)
        assert r1["assignment_table"] == r2["assignment_table"]


# ---------------------------------------------------------------------------
# Random QDA
# ---------------------------------------------------------------------------

class TestRandomQdaMatrix:
    def test_row_count(self):
        r = generate_random_qda_matrix(8, SAMPLES_4, random_seed=1)
        _slot_count(r, 8)

    def test_all_samples_per_row(self):
        r = generate_random_qda_matrix(8, SAMPLES_4, random_seed=1)
        for row in r["assignment_table"]:
            assert set(row["sample_ids"]) == set(SAMPLES_4)

    def test_rows_differ(self):
        # With random seed, each row should usually have different ordering
        r = generate_random_qda_matrix(10, SAMPLES_4, random_seed=1)
        orders = [tuple(row["sample_ids"]) for row in r["assignment_table"]]
        assert len(set(orders)) > 1  # not all identical

    def test_blind_codes_unique_per_row(self):
        r = generate_random_qda_matrix(6, SAMPLES_4, random_seed=4)
        _blind_codes_unique_per_row(r)

    def test_deterministic_with_seed(self):
        r1 = generate_random_qda_matrix(6, SAMPLES_4, random_seed=20)
        r2 = generate_random_qda_matrix(6, SAMPLES_4, random_seed=20)
        assert r1["assignment_table"] == r2["assignment_table"]

    def test_correct_blind_code_is_none(self):
        r = generate_random_qda_matrix(6, SAMPLES_4, random_seed=1)
        for row in r["assignment_table"]:
            assert row["correct_blind_code"] is None
