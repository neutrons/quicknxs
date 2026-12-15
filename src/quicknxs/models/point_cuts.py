"""Helpers to apply the per-run "cut first/last N points" settings to data arrays."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from quicknxs.models.configuration import Configuration


def kept_points_slice(n_total: int, n_cut_start: int, n_cut_end: int) -> slice:
    """Return the slice of points kept after removing points from both ends of an array.

    Negative cut values count as zero. When the cuts cover all points, the returned slice is empty.

    Parameters
    ----------
    n_total
        Number of points in the array
    n_cut_start
        Number of points to remove from the start of the array
    n_cut_end
        Number of points to remove from the end of the array

    Returns
    -------
    slice
        Slice with ``0 <= start <= stop <= n_total``
    """
    start = min(max(int(n_cut_start), 0), n_total)
    stop = max(n_total - max(int(n_cut_end), 0), start)
    return slice(start, stop)


def q_ordered_slice(n_total: int, configuration: Configuration) -> slice:
    """Return the kept points of an array ordered by ascending Q, such as the specular reflectivity.

    The ``cut_first_n_points`` low-Q points are removed from the start of the array and the
    ``cut_last_n_points`` high-Q points from the end.

    Parameters
    ----------
    n_total
        Number of points in the array
    configuration
        Reduction configuration of the run

    Returns
    -------
    slice
        Slice of the kept points
    """
    return kept_points_slice(n_total, configuration.cut_first_n_points, configuration.cut_last_n_points)


def tof_ordered_slice(n_total: int, configuration: Configuration) -> slice:
    """Return the kept points of an array ordered by ascending time of flight, such as the off-specular data.

    Q descends as time of flight ascends, so the ``cut_last_n_points`` high-Q points are removed from
    the start of the array and the ``cut_first_n_points`` low-Q points from the end.

    Parameters
    ----------
    n_total
        Number of points in the array
    configuration
        Reduction configuration of the run

    Returns
    -------
    slice
        Slice of the kept points
    """
    return kept_points_slice(n_total, configuration.cut_last_n_points, configuration.cut_first_n_points)
