import copy
from unittest import mock

import mantid.simpleapi as api
import numpy as np
import pytest

from quicknxs.exceptions import NormalizeToUnityQCutoffError
from quicknxs.models.configuration import Configuration, QBinningType
from quicknxs.models.data_manipulation import (
    _get_polynomial_fit_stitching_scaling_factor,
    _get_stitching_overlap_region,
    extract_metadata,
    generate_short_script,
    stitch_reflectivity,
)
from quicknxs.models.data_set import NexusData
from quicknxs.presenters.data_manager import DataManager

mock_reduced_file_str = (
    "# Datafile created by QuickNXS 3.1.0.dev2\n"
    "# Datafile created using Mantid 6.6.0\n"
    "# Date: 2023-07-05 13:31:21\n"
    "# Type: Specular\n"
    "# Input file indices: 42112,42116,42113\n"
    "# Extracted states: -+\n"
    "#\n"
    "# [Direct Beam Runs]\n"
    "#    DB_ID        P0        PN     x_pos   x_width     y_pos   y_width    bg_pos  bg_width      dpix       tth    number      File\n"  # noqa: E501
    "#        1         0         0       195        12     126.5       155        55        24       194         0     42099  data/quicknxs-data/REF_M_42099.nxs.h5\n"  # noqa: E501
    "#        2         0         0       195        12       127       154        55        24       194         0     42100  data/quicknxs-data/REF_M_42100.nxs.h5\n"  # noqa: E501
    "#        3         0         0       195        12       127       154        55        24       194         0     42100  data/quicknxs-data/REF_M_42100.nxs.h5\n"  # noqa: E501
    "#\n"
    "# [Data Runs]\n"
    "#    scale        P0        PN     x_pos   x_width     y_pos   y_width    bg_pos  bg_width       fan      dpix       tth    number       DB_ID      File\n"  # noqa: E501
    "#        1        15        10       167        12     163.5      72.9        55        24     False       194  0.00653668   42112           1  data/quicknxs-data/REF_M_42112.nxs.h5\n"  # noqa: E501
    "# 0.183654        15        10     189.3        12     162.2      68.3        55        24     False       194  0.799577     42116           2  data/quicknxs-data/REF_M_42116.nxs.h5\n"  # noqa: E501
    "#   0.1375        15        10     167.5        12     159.9      67.4        55        24     False       194  0.798876     42113           3  data/quicknxs-data/REF_M_42113.nxs.h5\n"  # noqa: E501
    "#\n"
    "# [Global Options]\n"
    "# name           value\n"
    "# sample_length  10.0\n"
    "#\n"
    "# [Data]\n"
    "#     Qz [1/A]	    R [a.u.]	   dR [a.u.]	   dQz [1/A]"
)


@pytest.fixture
def mocker_file_open(mocker):
    mocked_reduced_file = mocker.mock_open(read_data=mock_reduced_file_str)
    mocker.patch("builtins.open", mocked_reduced_file)


@pytest.fixture
def stitching_config():
    settings = {
        "use_dangle": True,
        "normalize_to_unity": False,
        "total_reflectivity_q_cutoff": 0.008,
        "do_final_rebin_global": False,
        "q_binning_step_global": -0.01,
        "match_direct_beam": True,
    }
    Configuration.setup_default_values()
    config = Configuration()
    for key in settings:
        setattr(config, key, settings[key])
    return config


@pytest.fixture
def stitching_reduction_list():
    """List of NexusData objects for testing of stitching."""

    class _MockCrossSectionData:
        """Test class to use instead of CrossSectionData, which requires EventWorkspaces."""

        def __init__(self, xs: str, config: Configuration, data_x: list, data_y: list, ws_name: str):
            self.name = xs
            self.configuration = copy.deepcopy(config)
            data_e = [0.1 * y for y in data_y]
            workspace = api.CreateWorkspace(DataX=data_x, DataY=data_y, DataE=data_e, OutputWorkspace=ws_name)
            self.ws = workspace
            self.q = self.ws.readX(0)[:].copy()
            self._r = np.ma.masked_equal(self.ws.readY(0)[:].copy(), 0)
            self._dr = self.ws.readE(0)[:].copy()

    configuration = Configuration()
    configuration.cut_first_n_points = 0
    configuration.cut_last_n_points = 0

    # create curve 1
    data_x = [1.0, 2.0, 3.0, 4.0]
    xs1_on_on = _MockCrossSectionData("On_On", configuration, data_x, [5.0, 5.0, 5.0, 5.0], "run1_on_on")
    xs1_on_off = _MockCrossSectionData("On_Off", configuration, data_x, [7.0, 7.0, 7.0, 7.0], "run1_on_off")
    curve1 = NexusData("path", configuration)
    curve1.cross_sections = {"On_On": xs1_on_on, "On_Off": xs1_on_off}

    # create curve 2
    data_x = [4.0, 5.0, 6.0, 7.0]
    xs2_on_on = _MockCrossSectionData("On_On", configuration, data_x, [3.0, 3.0, 3.0, 3.0], "run2_on_on")
    xs2_on_off = _MockCrossSectionData("On_Off", configuration, data_x, [2.0, 2.0, 2.0, 2.0], "run2_on_off")
    curve2 = NexusData("path", configuration)
    curve2.cross_sections = {"On_On": xs2_on_on, "On_Off": xs2_on_off}

    # create curve 3
    data_x = [7.0, 8.0, 9.0, 10.0]
    xs3_on_on = _MockCrossSectionData("On_On", configuration, data_x, [1.0, 1.0, 1.0, 1.0], "run3_on_on")
    xs3_on_off = _MockCrossSectionData("On_Off", configuration, data_x, [1.0, 1.0, 1.0, 1.0], "run3_on_off")
    curve3 = NexusData("path", configuration)
    curve3.cross_sections = {"On_On": xs3_on_on, "On_Off": xs3_on_off}

    return [curve1, curve2, curve3]


class TestDataManipulation:
    """Main test class for data manipulation functions."""

    @pytest.mark.datarepo
    def test_stitch_reflectivity(self, data_server, mocker_file_open, stitching_config):
        manager = DataManager(data_server.directory)
        manager.load_data_from_reduced_file(data_server.directory, stitching_config)
        if len(manager.reduction_list) < 1:
            raise OSError("Files missing.")
        scaling_factors, scaling_errors = stitch_reflectivity(manager.reduction_list, "Off_On", False, 0.008)
        assert scaling_factors == pytest.approx([1.0, 0.1809, 0.1556], abs=0.001)
        assert scaling_errors == pytest.approx([0.0, 0.003, 0.005], abs=0.001)

    @pytest.mark.datarepo
    def test_stitch_reflectivity_const_q(self, data_server, mocker_file_open, stitching_config):
        """Test stitching with constant Q binning."""
        stitching_config.q_binning_type_run = QBinningType.CONST_Q
        stitching_config.q_binning_step_run = -0.01

        manager = DataManager(data_server.directory)
        manager.load_data_from_reduced_file(data_server.directory, stitching_config)
        if len(manager.reduction_list) < 1:
            raise OSError("Files missing.")
        # Runs are stitched from low to high Q
        assert [data.run_number for data in manager.reduction_list] == ["42112", "42116", "42113"]
        scaling_factors, scaling_errors = stitch_reflectivity(manager.reduction_list, "Off_On", False, 0.008)
        assert scaling_factors == pytest.approx([1.0, 0.396, 1.779], abs=0.001)
        assert scaling_errors == pytest.approx([0.0, 0.109, 0.543], abs=0.001)

    @pytest.mark.parametrize(
        "normalize_to_unity, global_fit, polynom_degree, expected_scaling_factors, expected_scaling_errors",
        [
            (False, False, None, [1.0, 1.66667, 5.0], [0.0, 0.23570, 1.00000]),
            (True, False, None, [0.2, 0.33333, 1.0], [0.02, 0.057735, 0.22361]),
            (False, True, None, [1.0, 2.4, 6.0], [0.0, 0.24403, 0.85988]),
            (True, True, None, [0.2, 0.48, 1.2], [0.02, 0.068455, 0.20970]),
            (False, False, 3, [1.0, 1.66667, 5.0], [0.0, 0.2, 1.0]),
            (True, False, 3, [0.2, 0.33333, 1.0], [0.02, 0.06, 0.2]),
            (False, True, 3, [1.0, 2.4, 6.0], [0.0, 0.2, 0.9]),
            (True, True, 3, [0.2, 0.48, 1.2], [0.02, 0.07, 0.2]),
        ],
    )
    def test_stitch_parameters(
        self,
        stitching_reduction_list,
        normalize_to_unity,
        global_fit,
        polynom_degree,
        expected_scaling_factors,
        expected_scaling_errors,
    ):
        """Test all combinations of the stitch_reflectivity parameters `normalize_to_unity` and `global_fit`.

        The fixture stitching_reduction_list has three runs with two cross-sections each: `On_On` and `On_Off`.
        When `global_fit` is True, both cross-sections are used to calculate the scaling factors.
        """
        q_cutoff = 1.5
        scaling_factors, scaling_errors = stitch_reflectivity(
            stitching_reduction_list, "On_On", normalize_to_unity, q_cutoff, global_fit, polynom_degree
        )
        assert scaling_factors == pytest.approx(expected_scaling_factors, abs=0.001)
        # higher tolerance because the polynomial fit to a constant value is ill-conditioned
        assert scaling_errors == pytest.approx(expected_scaling_errors, rel=0.2)
        # Delete workspaces
        api.mtd.clear()

    def test_get_stitching_overlap_region(self):
        """Test of helper function _get_stitching_overlap_region."""
        x1 = [1, 2, 3, 4, 5]
        x2 = [3, 4, 5, 6, 7]
        x3 = [7, 8, 9, 10, 11]
        y = [1, 1, 1, 1]
        ws1 = api.CreateWorkspace(x1, y)
        ws2 = api.CreateWorkspace(x2, y)
        ws3 = api.CreateWorkspace(x3, y)

        # with overlap
        xmin, xmax = _get_stitching_overlap_region(ws1, ws2, 1)
        assert (xmin, xmax) == pytest.approx((2, 6))

        # without overlap
        xmin, xmax = _get_stitching_overlap_region(ws1, ws3, 1)
        assert (xmin, xmax) == pytest.approx((5, 7))

        # wrong order
        with pytest.raises(ValueError) as error_info:
            xmin, xmax = _get_stitching_overlap_region(ws2, ws1, 1)
        assert str(error_info.value) == "x-range for ws_lo must not be higher than x-range for ws_hi"

        # delete workspaces
        api.mtd.clear()

    def test_get_polynomial_fit_stitching_scaling_factor(self):
        """Test of helper function _get_polynomial_fit_stitching_scaling_factor.

        Tests stitching of two parts of a parabola x^2 with no overlap in the x-range
        """
        rng = np.random.default_rng(745841)

        x1 = np.arange(0, 10)
        y1 = x1**2 + rng.normal(0.0, 0.001)
        ws1 = api.CreateWorkspace(x1, y1)

        expected_scale_factor = 3.2
        x2 = np.arange(12, 20)
        y2 = x2**2 / expected_scale_factor + rng.normal(0.0, 0.001)
        ws2 = api.CreateWorkspace(x2, y2)

        # test expected output
        fit_output = _get_polynomial_fit_stitching_scaling_factor(ws1, ws2, 3, 3)
        assert fit_output["scale_factor_value"] == pytest.approx(expected_scale_factor, abs=1e-3)
        assert fit_output["scale_factor_error"] == pytest.approx(0.26968, abs=1e-3)
        assert fit_output["polynomial_coeff"] == pytest.approx([0.0, 0.0, 1.0, 0.0], abs=1e-2)

        # test exception due to not enough points
        with pytest.raises(RuntimeError) as error_info:
            _get_polynomial_fit_stitching_scaling_factor(ws1, ws2, 5, 3)
        assert "Levenberg-Marquardt minimizer failed to initialize" in str(error_info.value)

    def test_stitch_normalize_to_unity_error(self, stitching_reduction_list):
        """Test that error is raised when the normalize to unity Q cutoff is too low."""
        q_cutoff = 0.5
        with pytest.raises(NormalizeToUnityQCutoffError):
            stitch_reflectivity(stitching_reduction_list, "On_On", True, q_cutoff)

    def test_generate_short_script(self, mocker):
        ws1 = mocker.MagicMock()
        ws2 = mocker.MagicMock()
        wsg = [ws1, ws2]
        mock_api = mocker.MagicMock()

        mock_reduction_list = [
            mocker.MagicMock(
                cross_sections={
                    "XS1": mocker.MagicMock(
                        _reflectivity_workspacegroup=wsg,
                        run_number=1,
                        configuration=mocker.MagicMock(cut_first_n_points=2, cut_last_n_points=3, scaling_factor=1.5),
                    )
                }
            )
        ]

        mock_reduction_list2 = [
            mocker.MagicMock(
                cross_sections={
                    "XS1": mocker.MagicMock(
                        _reflectivity_workspacegroup=ws2,
                        run_number=1,
                        configuration=mocker.MagicMock(cut_first_n_points=2, cut_last_n_points=3, scaling_factor=1.5),
                    )
                }
            )
        ]

        mocker.patch("quicknxs.models.data_manipulation.api", mock_api)
        mocker.patch("quicknxs.models.data_manipulation.mantid.__version__", "6.0.0")
        mocker.patch("time.strftime", return_value="2025-03-12")

        mock_api.GeneratePythonScript.return_value = "Generated script"
        ws1.readX.return_value = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
        ws2.readX.return_value = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10]

        # Call with a WorkspaceGroup
        mock_api.mtd.__getitem__.return_value = [ws1]
        result = generate_short_script(mock_reduction_list)
        mock_api.GeneratePythonScript.assert_called_once_with(ws1)

        mock_api.GeneratePythonScript.reset_mock()

        # Call with a single workspace
        mock_api.mtd.__getitem__.return_value = [ws2]
        result = generate_short_script(mock_reduction_list2)
        mock_api.GeneratePythonScript.assert_called_once_with(ws2)

        assert "# Mantid version 6.0.0" in result
        assert "Generated script" in result
        assert "XMin=2, XMax=7" in result

    @pytest.mark.parametrize("cut_first, cut_last", [(6, 5), (0, 20)])
    def test_generate_short_script_all_points_cut(self, mocker, cut_first, cut_last):
        """A run with all points cut is left out of the script."""
        ws = mocker.MagicMock()
        ws.readX.return_value = list(range(11))
        mock_api = mocker.MagicMock()
        mock_api.mtd.__getitem__.return_value = [ws]
        mock_api.GeneratePythonScript.return_value = "Generated script"
        mocker.patch("quicknxs.models.data_manipulation.api", mock_api)

        reduction_list = [
            mocker.MagicMock(
                cross_sections={
                    "XS1": mocker.MagicMock(
                        _reflectivity_workspacegroup=[ws],
                        run_number=1,
                        configuration=mocker.MagicMock(
                            cut_first_n_points=cut_first, cut_last_n_points=cut_last, scaling_factor=1.0
                        ),
                    )
                }
            )
        ]

        result = generate_short_script(reduction_list)

        mock_api.GeneratePythonScript.assert_not_called()
        assert "CropWorkspace" not in result
        assert "# Run:1 left out: all points were cut" in result

    @pytest.mark.datarepo
    @pytest.mark.parametrize(
        "data_file, expected",
        [
            ("REF_M_24945_event.nxs", {"mid_q": 6.26641549137356e-08, "is_direct_beam": False}),
            ("REF_M_42112.nxs.h5", {"mid_q": 0.00013398646965655087, "is_direct_beam": False}),
        ],
    )
    def test_extract_metadata(self, data_server, data_file, expected):
        """Test the extract_metadata function."""
        manager = DataManager(data_server.directory)
        fp = f"{data_server.directory}/quicknxs-data/{data_file}"
        metadata = extract_metadata(fp)
        assert metadata.mid_q == expected["mid_q"]
        assert metadata.is_direct_beam == expected["is_direct_beam"]

    def make_mock_xs(self, run_number, wavelength, slitwidth):
        return mock.Mock(
            run_number=run_number,
            lambda_center=wavelength,
            slit1_width=slitwidth[0],
            slit2_width=slitwidth[1],
            slit3_width=slitwidth[2],
        )

    def make_mock_run(self, run_number, wavelength, slitwidth):
        return mock.Mock(
            run_number=run_number,
            cross_sections={"Off_Off": self.make_mock_xs(run_number, wavelength, slitwidth)},
        )

    def test_find_best_direct_beam(self):
        # make a mock run
        lam = 5.3
        active_config = Configuration()
        scatter = self.make_mock_xs(5, lam, (1.0, 1.0, 1.0))
        scatter.configuration = active_config
        # make some mock direct beam runs
        # 1. match on lambda, near match on slits -- accepted
        # 2. mismatch on lambda, exact match on slits -- rejected
        # 4. match on lambda, further match on slits, closer run -- rejected
        beam1 = self.make_mock_run(1, lam, (0.9, 1.1, 0.9))
        beam2 = self.make_mock_run(2, lam + 1.0, (1.0, 1.0, 1.0))
        beam3 = self.make_mock_run(4, lam, (0.8, 1.1, 0.9))

        # make the mock data manager
        manager = DataManager("mock_dir")
        manager.direct_beam_list = [beam1, beam2, beam3]
        manager.active_cross_section = scatter
        manager._nexus_data = mock.Mock(set_parameter=mock.Mock())

        # run the function -- should set with beam1
        manager.find_best_direct_beam()
        manager._nexus_data.set_parameter.assert_called_once_with("direct_beam", beam1.run_number)


if __name__ == "__main__":
    pytest.main([__file__])
