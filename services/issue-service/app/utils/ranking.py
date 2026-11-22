
ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
BASE = len(ALPHABET)
RANK_LENGTH = 12
MAX_RANK_LENGTH = 64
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
    """Decode a base62 rank."""
    _validate_rank(rank)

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
    """Return the shortest base62 key between two lexicographic ranks."""
    if lower is not None:
        _validate_rank(lower)
    if upper is not None:
        _validate_rank(upper)

    if lower is not None and upper is not None and lower >= upper:
        raise ValueError("Lower rank must be less than upper rank")

    if lower is None and upper is None:
        return ALPHABET[BASE // 2]

    if lower is None:
        upper_digit = ALPHABET.index(upper[0])
        if upper_digit > 0:
            return ALPHABET[upper_digit // 2]
        if len(upper) > 1:
            return ALPHABET[0]
        raise RankSpaceExhaustedError()

    if upper is None:
        for index, character in enumerate(lower):
            digit = ALPHABET.index(character)
            if digit < BASE - 1:
                midpoint = (digit + BASE) // 2
                return lower[:index] + ALPHABET[midpoint]
        return _checked(lower + ALPHABET[BASE // 2])

    common_length = 0
    while (
        common_length < min(len(lower), len(upper))
        and lower[common_length] == upper[common_length]
    ):
        common_length += 1

    if common_length == len(lower):
        candidate = lower + ALPHABET[0]
        if candidate == upper:
            raise RankSpaceExhaustedError()
        return _checked(candidate)

    lower_digit = ALPHABET.index(lower[common_length])
    upper_digit = ALPHABET.index(upper[common_length])
    if upper_digit - lower_digit > 1:
        midpoint = (lower_digit + upper_digit) // 2
        return lower[:common_length] + ALPHABET[midpoint]

    return _checked(lower + ALPHABET[0])


def _validate_rank(rank: str) -> None:
    if not rank or len(rank) > MAX_RANK_LENGTH:
        raise ValueError("Invalid rank length")
    if any(character not in ALPHABET for character in rank):
        raise ValueError("Invalid rank character")


def _checked(rank: str) -> str:
    if len(rank) > MAX_RANK_LENGTH:
        raise RankSpaceExhaustedError()
    return rank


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
