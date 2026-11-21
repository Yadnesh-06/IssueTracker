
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
    assert decode_rank(rank) == RANK_GAP


def test_append_rank_increases():
    first = rank_between(None, None)
    second = rank_between(first, None)

    assert decode_rank(second) > decode_rank(first)


def test_rank_between_two_values():
    lower = encode_rank(100)
    upper = encode_rank(200)

    middle = rank_between(lower, upper)

    assert 100 < decode_rank(middle) < 200


def test_rank_space_exhaustion():
    lower = encode_rank(100)
    upper = encode_rank(101)

    with pytest.raises(RankSpaceExhaustedError):
        rank_between(lower, upper)


def test_rebalance_ranks_are_ordered_and_unique():
    ranks = rebalance_ranks(10)
    values = [decode_rank(rank) for rank in ranks]

    assert len(ranks) == 10
    assert len(set(ranks)) == 10
    assert values == sorted(values)
