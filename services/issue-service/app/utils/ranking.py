
ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
BASE = len(ALPHABET)
RANK_LENGTH = 12
MAX_RANK = BASE**RANK_LENGTH - 1
RANK_GAP = 2**32


class RankSpaceExhaustedError(Exception):
    """Raised when no rank is available between two existing ranks."""


def encode_rank(value: int) -> str:
    """Encode an integer as a fixed-width base62 rank."""
    if not 0 <= value <= MAX_RANK:
        raise ValueError("Rank value is outside the supported range")

    characters = []

    for _ in range(RANK_LENGTH):
        value, remainder = divmod(value, BASE)
        characters.append(ALPHABET[remainder])

    return "".join(reversed(characters))


def decode_rank(rank: str) -> int:
    """Decode a fixed-width base62 rank."""
    if len(rank) != RANK_LENGTH:
        raise ValueError("Invalid rank length")

    value = 0

    for character in rank:
        try:
            digit = ALPHABET.index(character)
        except ValueError as exc:
            raise ValueError("Invalid rank character") from exc

        value = value * BASE + digit

    return value


def rank_between(
    lower: str | None,
    upper: str | None,
) -> str:
    """Generate a rank between two existing ranks."""
    lower_value = decode_rank(lower) if lower is not None else 0
    upper_value = decode_rank(upper) if upper is not None else MAX_RANK

    if lower_value >= upper_value:
        raise ValueError("Lower rank must be less than upper rank")

    if lower is None and upper is None:
        return encode_rank(RANK_GAP)

    if upper is None:
        candidate = lower_value + RANK_GAP

        if candidate > MAX_RANK:
            raise RankSpaceExhaustedError()

        return encode_rank(candidate)

    if lower is None:
        candidate = upper_value - RANK_GAP

        if candidate <= 0:
            raise RankSpaceExhaustedError()

        return encode_rank(candidate)

    if upper_value - lower_value <= 1:
        raise RankSpaceExhaustedError()

    return encode_rank((lower_value + upper_value) // 2)


def rebalance_ranks(count: int) -> list[str]:
    """Generate evenly spaced ranks for existing issues."""
    if count < 0:
        raise ValueError("Count cannot be negative")

    if count == 0:
        return []

    step = MAX_RANK // (count + 1)

    return [
        encode_rank(step * index)
        for index in range(1, count + 1)
    ]
