from pathlib import Path

from normacheck.extractor import extract_regex
from normacheck.rules import OK, VIOLATION, WARNING, ProjectParams, Room, check_project

EXAMPLE = Path(__file__).parent.parent / "data" / "examples" / "poyasnitelnaya_zapiska.txt"


def status(findings, rule_id):
    return [f.status for f in findings if f.rule_id == rule_id]


def test_empty_project_gives_no_findings():
    assert check_project(ProjectParams()) == []


def test_ramp_slope():
    assert status(check_project(ProjectParams(ramp_slope_percent=5)), "RAMP-SLOPE") == [OK]
    assert status(check_project(ProjectParams(ramp_slope_percent=10)), "RAMP-SLOPE") == [VIOLATION]
    # до 8 % допускается только в затесненных местах при подъёме до 0,8 м
    assert status(check_project(ProjectParams(ramp_slope_percent=8, ramp_rise_m=0.5)), "RAMP-SLOPE") == [WARNING]
    assert status(check_project(ProjectParams(ramp_slope_percent=8, ramp_rise_m=1.0)), "RAMP-SLOPE") == [VIOLATION]


def test_living_room_depends_on_apartment_size():
    one = ProjectParams(rooms=[Room("кв.1", 1, "Общая", "общая комната", 14.5)])
    two = ProjectParams(rooms=[Room("кв.2", 2, "Общая", "общая комната", 14.5)])
    assert status(check_project(one), "ROOM-LIVING") == [OK]
    assert status(check_project(two), "ROOM-LIVING") == [VIOLATION]


def test_bedroom_for_two():
    p = ProjectParams(rooms=[Room("кв.2", 2, "Спальня", "спальня", 9.0, 2), Room("кв.2", 2, "Спальня", "спальня", 9.0, 1)])
    assert status(check_project(p), "ROOM-BEDROOM") == [VIOLATION, OK]


def test_corridor_width_depends_on_length():
    assert status(check_project(ProjectParams(corridor_width_m=1.5, corridor_length_m=30)), "CORRIDOR-WIDTH") == [OK]
    assert status(check_project(ProjectParams(corridor_width_m=1.5, corridor_length_m=45)), "CORRIDOR-WIDTH") == [VIOLATION]


def test_parking_mgn_ten_percent_rounds_up():
    assert status(check_project(ProjectParams(parking_total=34, parking_mgn=3)), "PARKING-MGN") == [VIOLATION]
    assert status(check_project(ProjectParams(parking_total=34, parking_mgn=4)), "PARKING-MGN") == [OK]
    assert status(check_project(ProjectParams(parking_total=8, parking_mgn=1)), "PARKING-MGN") == [OK]


def test_emergency_exit_required_above_15m_with_one_stair():
    base = dict(top_floor_level_m=24, apartments_area_per_floor_m2=400, staircases_count=1)
    assert status(check_project(ProjectParams(**base, has_emergency_exits=False)), "EMERGENCY-EXIT") == [VIOLATION]
    assert status(check_project(ProjectParams(**base, has_emergency_exits=True)), "EMERGENCY-EXIT") == [OK]
    low = dict(base, top_floor_level_m=12)
    assert status(check_project(ProjectParams(**low, has_emergency_exits=False)), "EMERGENCY-EXIT") == []


def test_lift_required_above_12m():
    assert status(check_project(ProjectParams(top_floor_level_m=15, has_lift=False)), "LIFT-REQUIRED") == [VIOLATION]
    assert status(check_project(ProjectParams(top_floor_level_m=9, has_lift=False)), "LIFT-REQUIRED") == []


def test_interrupted_insolation_needs_half_hour_more():
    assert status(check_project(ProjectParams(insolation_hours=2.0)), "INSOLATION") == [OK]
    assert status(check_project(ProjectParams(insolation_hours=2.0, insolation_interrupted=True, floors=9)), "INSOLATION") == [VIOLATION]


def test_example_document_end_to_end():
    p = extract_regex(EXAMPLE.read_text(encoding="utf-8"))
    assert p.floors == 9 and p.corridor_width_m == 1.3 and p.ramp_slope_percent == 10
    assert p.has_emergency_exits is False and len(p.rooms) == 9
    findings = check_project(p)
    bad = {f.rule_id for f in findings if f.status == VIOLATION}
    assert {"RAMP-SLOPE", "CORRIDOR-WIDTH", "STAIR-WIDTH", "EMERGENCY-EXIT", "PARKING-MGN", "THRESHOLD"} <= bad


def test_from_dict_tolerates_model_output():
    p = ProjectParams.from_dict({"floors": "9", "corridor_width_m": "1,3", "has_lift": "да", "unknown": 1,
                                 "rooms": [{"type": "кухня", "area_m2": 7.4, "apartment_rooms": 1, "junk": 0}]})
    assert p.floors == 9 and p.corridor_width_m == 1.3 and p.has_lift is True and p.rooms[0].area_m2 == 7.4
