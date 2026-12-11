import numpy as np
import pytest

from quicknxs.enums import NexusDataType
from quicknxs.models.configuration import Configuration
from quicknxs.models.data_set import CrossSectionData, NexusData


def _get_cross_section_data():
    """Get instance of CrossSectionData for testing."""
    config = Configuration()
    config.peak_position = 3
    config.peak_width = 1
    config.low_res_position = 2
    config.low_res_width = 2
    xs = CrossSectionData("On_Off", config)
    pixel_counts = [[0, 0, 1, 1, 0, 0], [0, 1, 3, 4, 1, 0], [0, 1, 2, 4, 1, 0], [0, 0, 1, 1, 0, 0]]
    pixel_counts = np.array(pixel_counts).astype(float)
    xs.data = np.array([pixel_counts, pixel_counts, pixel_counts]).T
    xs.raw_error = np.ones_like(xs.data)
    xs.tof_edges = np.array([0.1, 0.2, 0.3, 0.4])
    xs.proton_charge = 8.03e5
    xs.dist_mod_det = 2.96
    return xs


class TestCrossSectionData:
    """Test CrossSectionData class."""

    def test_r_scaling_factor(self):
        config = Configuration()
        xs = CrossSectionData("On_Off", config)
        xs._r = 0.8
        xs._dr = 0.1
        setattr(xs.configuration, "scaling_factor", 0.35)
        setattr(xs.configuration, "scaling_error", 0.01)

        assert xs.r == pytest.approx(0.28, rel=1e-6)
        assert xs.dr == pytest.approx(0.035902646, rel=1e-6)

    def test_get_tof_counts_table(self, mocker):
        """Test of method get_tof_counts_table."""
        mocker.patch("quicknxs.models.data_set.CrossSectionData.prepare_plot_data")
        rel_tol = 1e-6
        xs = _get_cross_section_data()
        data_table, header = xs.get_tof_counts_table()
        assert len(data_table) == 3
        assert data_table[0][0] == pytest.approx(0.15, rel_tol)  # tof
        assert data_table[0][1] == pytest.approx(2.0046381e-4, rel_tol)  # wavelength
        assert data_table[0][2] == pytest.approx(13.0 / xs.proton_charge, rel_tol)  # counts normalized
        assert data_table[0][3] == pytest.approx(2.0 / xs.proton_charge, rel_tol)  # counts normalized error
        assert data_table[0][4] == pytest.approx(13.0, rel_tol)  # counts
        assert data_table[0][5] == pytest.approx(2.0, rel_tol)  # counts error
        assert data_table[0][6] == 4  # size of ROI


class TestNexusData:
    """Test NexusData class."""

    def test_clone_and_rename_event_workspaces(self, data_server):
        """Test that NexusData.clone_and_rename_event_workspaces() creates Mantid workspaces with expected names and types."""

        config = Configuration()
        filepath = data_server.path_to("REF_M_40785.nxs.h5")
        nexus_data = NexusData(filepath, config)
        for xs in nexus_data.cross_sections:
            current_name = xs._event_workspace
            assert current_name.startswith("REF_M_40785")
        nexus_data.clone_and_rename_event_workspaces(NexusDataType.REFLECTED)
        for xs in nexus_data.cross_sections:
            current_name = xs._event_workspace
            assert current_name.startswith("REF_M_40785")
            assert current_name.endswith("_REFLECTED")
        nexus_data.clone_and_rename_event_workspaces(NexusDataType.DIRECT_BEAM)
        for xs in nexus_data.cross_sections:
            current_name = xs._event_workspace
            assert current_name.startswith("REF_M_40785")
            assert current_name.endswith("_DIRECT_BEAM")
            assert "_REFLECTED" not in current_name
        nexus_data.clone_and_rename_event_workspaces(NexusDataType.UNDEFINED)
        for xs in nexus_data.cross_sections:
            current_name = xs._event_workspace
            assert current_name.startswith("REF_M_40785")
            assert current_name.endswith("_UNDEFINED")
            assert "_REFLECTED" not in current_name
            assert "_DIRECT_BEAM" not in current_name

    @staticmethod
    def _nexus_data_with_reflectivity(curves: dict[str, tuple[list[float], list[float]]]) -> NexusData:
        """Build a NexusData with the given (Q, R) curves per cross-section, without loading a file.

        Q values are in inverse Angstrom.
        """
        nexus_data = NexusData("/tmp/REF_M_1.nxs.h5", Configuration())
        for name, (q, r) in curves.items():
            xs = CrossSectionData(name, Configuration())
            xs.q = np.array(q)
            xs._r = np.array(r)
            nexus_data.cross_sections[name] = xs
        return nexus_data

    def test_get_q_range_ignores_zero_reflectivity_points(self):
        """Zero-reflectivity bins, such as the low-Q padding from constant-Q binning, are outside the Q range."""
        nexus_data = self._nexus_data_with_reflectivity(
            {
                "Off_Off": ([0.001, 0.002, 0.01, 0.02, 0.03, 0.04], [0.0, 0.0, 0.5, 0.4, 0.3, 0.0]),
                "On_Off": ([0.001, 0.002, 0.012, 0.022, 0.035, 0.04], [0.0, 0.0, 0.6, 0.0, 0.2, 0.0]),
            }
        )
        assert nexus_data.get_q_range() == pytest.approx((0.01, 0.035))

    def test_get_q_range_ignores_masked_zero_reflectivity_points(self):
        """Zero-reflectivity bins stored as masked values are outside the Q range."""
        nexus_data = self._nexus_data_with_reflectivity(
            {"Off_Off": ([0.001, 0.002, 0.01, 0.02, 0.03], [0.0, 0.0, 0.5, 0.4, 0.0])}
        )
        xs = nexus_data.cross_sections["Off_Off"]
        xs._r = np.ma.masked_equal(xs._r, 0)
        assert nexus_data.get_q_range() == pytest.approx((0.01, 0.02))

    def test_get_q_range_all_zero_reflectivity_uses_full_q_axis(self):
        """A cross-section without any non-zero reflectivity falls back to its full Q axis."""
        nexus_data = self._nexus_data_with_reflectivity({"Off_Off": ([0.001, 0.01, 0.02], [0.0, 0.0, 0.0])})
        assert nexus_data.get_q_range() == pytest.approx((0.001, 0.02))

    def test_get_q_range_without_reflectivity(self):
        """The Q range is unknown before reflectivity is calculated."""
        nexus_data = NexusData("/tmp/REF_M_1.nxs.h5", Configuration())
        nexus_data.cross_sections["Off_Off"] = CrossSectionData("Off_Off", Configuration())
        assert nexus_data.get_q_range() == (None, None)


if __name__ == "__main__":
    pytest.main([__file__])
