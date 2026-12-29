from sastadev.metadata import Meta
from sastadev.parse_criteria import compute_penalty


def test_compute_penalty_counts_repeated_metadata_once():
    change = Meta('edit', 'x', penalty=3)
    assert compute_penalty(None, [change, change]) == 3


def test_compute_penalty_counts_equal_metadata_once_per_position():
    changes = [Meta('edit', 'x', annotatedposlist=[pos], penalty=3) for pos in (1, 2, 1)]
    assert compute_penalty(None, changes) == 6
    assert [change.annotatedposlist for change in changes] == [[1], [2], [1]]


def test_compute_penalty_without_metadata():
    assert compute_penalty(None, []) == 0
