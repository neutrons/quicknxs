import pytest

from quicknxs.enums import ReductionTableColumn
from quicknxs.views.main_window import MainWindow
from tests.ui import ui_utilities


def test_cut_points_spinboxes_allow_more_than_200_points(qtbot):
    main_window = MainWindow()
    qtbot.addWidget(main_window)

    for spinbox in (main_window.ui.rangeStart, main_window.ui.rangeEnd):
        assert spinbox.minimum() == 0
        assert spinbox.maximum() == 9999
        spinbox.setValue(500)
        assert spinbox.value() == 500


@pytest.mark.datarepo
@pytest.mark.parametrize("column", [ReductionTableColumn.NUM_LEFT, ReductionTableColumn.NUM_RIGHT])
@pytest.mark.parametrize("text", ["-5", "abc", "2.5", "10000"])
def test_reduction_table_rejects_invalid_cut_points(qtbot, column, text):
    """An invalid number of points to cut is refused and the cell shows the previous value."""
    main_window = MainWindow()
    qtbot.addWidget(main_window)
    reduction_table = main_window.ui.reductionTable

    ui_utilities.setText(main_window.numberSearchEntry, str(42100), press_enter=True)
    ui_utilities.set_current_file_by_run_number(main_window, 42112)
    main_window.actionAddRefl.triggered.emit()
    main_window.set_active_reduction_data(True, 0)

    parameter = "cut_first_n_points" if column == ReductionTableColumn.NUM_LEFT else "cut_last_n_points"
    run = main_window.data_manager.reduction_list[0]
    previous_value = run.get_parameter(parameter)

    ui_utilities.setText(reduction_table.item(0, column), text, press_enter=False)

    assert run.get_parameter(parameter) == previous_value
    assert reduction_table.item(0, column).text() == str(previous_value)


@pytest.mark.datarepo
def test_reduction_table_accepts_large_cut_points(qtbot):
    main_window = MainWindow()
    qtbot.addWidget(main_window)
    reduction_table = main_window.ui.reductionTable

    ui_utilities.setText(main_window.numberSearchEntry, str(42100), press_enter=True)
    ui_utilities.set_current_file_by_run_number(main_window, 42112)
    main_window.actionAddRefl.triggered.emit()
    main_window.set_active_reduction_data(True, 0)

    ui_utilities.setText(reduction_table.item(0, ReductionTableColumn.NUM_RIGHT), "500", press_enter=False)

    assert main_window.data_manager.reduction_list[0].get_parameter("cut_last_n_points") == 500
