import numpy as np
import pytest

from quicknxs.models.configuration import Configuration
from quicknxs.models.point_cuts import kept_points_slice, q_ordered_slice, tof_ordered_slice


@pytest.mark.parametrize(
    "n_total, n_cut_start, n_cut_end, expected",
    [
        (10, 0, 0, slice(0, 10)),
        (10, 2, 3, slice(2, 7)),
        (10, 5, 5, slice(5, 5)),  # cuts cover all points
        (10, 6, 6, slice(6, 6)),  # cuts overlap
        (10, 0, 15, slice(0, 0)),  # end cut alone is larger than the array
        (10, 15, 0, slice(10, 10)),  # start cut alone is larger than the array
        (10, 300, 300, slice(10, 10)),
        (10, -3, -2, slice(0, 10)),  # negative cuts count as zero
        (0, 1, 1, slice(0, 0)),
    ],
)
def test_kept_points_slice(n_total, n_cut_start, n_cut_end, expected):
    kept = kept_points_slice(n_total, n_cut_start, n_cut_end)
    assert kept == expected
    assert 0 <= kept.start <= kept.stop <= n_total


def test_kept_points_slice_never_wraps_around():
    """A cut larger than the array keeps no points instead of counting from the other end."""
    data = np.arange(120)
    assert len(data[kept_points_slice(len(data), 10, 150)]) == 0
    assert len(data[kept_points_slice(len(data), 0, 200)]) == 0


def test_q_ordered_slice_cuts_low_q_from_start():
    config = Configuration()
    config.cut_first_n_points = 2
    config.cut_last_n_points = 3
    data = np.arange(10)
    np.testing.assert_array_equal(data[q_ordered_slice(len(data), config)], [2, 3, 4, 5, 6])


def test_tof_ordered_slice_cuts_high_q_from_start():
    config = Configuration()
    config.cut_first_n_points = 2
    config.cut_last_n_points = 3
    data = np.arange(10)
    np.testing.assert_array_equal(data[tof_ordered_slice(len(data), config)], [3, 4, 5, 6, 7])
