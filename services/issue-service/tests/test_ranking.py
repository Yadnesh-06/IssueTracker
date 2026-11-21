
import pytest
from app.utils.ranking import (
    RANK_GAP,
    RankSpaceExhaustedError,
    decode_rank,
    encode_rank,
    rank_between,
    rebalance_ranks,
)


def test_encode_decode_round_trip():
    value = RANK_GAP * 10
    assert decode_rank(encode_rank(value)) == value


def test_first_rank_uses_gap():
    rank = rank_between(None, None)
    assert rank == "V"


def test_append_rank_increases():
    first = rank_between(None, None)
    second = rank_between(first, None)

    assert decode_rank(second) > decode_rank(first)


def test_rank_between_two_values():
    lower = "a0"
    upper = "a4"

    middle = rank_between(lower, upper)

    assert lower < middle < upper


def test_rank_space_exhaustion():
    with pytest.raises(RankSpaceExhaustedError):
        rank_between("a", "a0")


def test_rank_midpoint_uses_base62_digit_distance():
    assert rank_between("A", "E") == "C"
    assert rank_between(None, "E") == "7"
    assert rank_between("y", None) == "z"


def test_rank_appends_when_neighbors_are_adjacent():
    lower = "A"
    upper = "B"

    middle = rank_between(lower, upper)

    assert lower < middle < upper
    assert middle == "A0"


def test_rank_space_exhaustion_when_maximum_length_is_reached():
    lower = "z" * 64

    with pytest.raises(RankSpaceExhaustedError):
        rank_between(lower, None)


@pytest.mark.parametrize("rank", ["", "a/", "0" * 65])
def test_decode_rank_rejects_invalid_rank_strings(rank):
    with pytest.raises(ValueError):
        decode_rank(rank)


def test_rebalance_ranks_are_ordered_and_unique():
    ranks = rebalance_ranks(10)
    values = [decode_rank(rank) for rank in ranks]

    assert len(ranks) == 10
    assert len(set(ranks)) == 10
    assert values == sorted(values)
