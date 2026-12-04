from cyanmanager.core.displays import place_windows, unique_ids
from cyanmanager.core.models import Display, Rect, WindowInfo


def test_identical_monitors_numbered_left_to_right():
    ds = [Display("hkc", "DP-2", "HKC", Rect(1920, 0, 1920, 1080)),
          Display("hisense", "HDMI-A-3", "Hisense", Rect(3840, 0, 2560, 1440)),
          Display("hkc", "DP-4", "HKC", Rect(0, 0, 1920, 1080))]
    assert [(d.connector, d.id) for d in unique_ids(ds)] == [("DP-4", "hkc-1"), ("DP-2", "hkc-2"), ("HDMI-A-3", "hisense")]


def test_window_display_from_connector_else_centre():
    ds = unique_ids([Display("a", "DP-1", "A", Rect(0, 0, 100, 100)), Display("b", "DP-2", "B", Rect(100, 0, 100, 100))])
    w1 = WindowInfo("1", "t", "", 1, Rect(90, 0, 50, 50), connector="DP-1")   # centre on DP-2, OS says DP-1
    w2 = WindowInfo("2", "t", "", 1, Rect(120, 0, 50, 50))
    w3 = WindowInfo("3", "t", "", 1, Rect(500, 500, 10, 10))
    assert [w.display_id for w in place_windows([w1, w2, w3], ds)] == ["a", "b", None]
