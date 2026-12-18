"""Тесты наглядного результата: зоны здания и индекс."""
from normacheck.rules import ProjectParams, VIOLATION, check_project
from normacheck.visual import building_svg, gauge_svg, group_by_zone, zone_of


def test_zone_mapping():
    assert zone_of("RAMP-SLOPE") == "ramp"
    assert zone_of("INSOLATION-PLAYGROUND") == "playground"
    assert zone_of("INSOLATION") == "sun"
    assert zone_of("ROOM-KITCHEN") == "apartments"


def test_zone_status_and_svg():
    f = check_project(ProjectParams(ramp_slope_percent=10.0, corridor_width_m=1.6))
    zones = group_by_zone(f)
    assert zones["ramp"].status == VIOLATION
    assert zones["parking"].status is None
    svg = building_svg(zones)
    assert svg.startswith("<svg") and "Пандус" in svg
    assert "52%" in gauge_svg(52.0)


def test_whatif_fixes_violation_and_keeps_types():
    from normacheck import whatif
    p = ProjectParams(ramp_slope_percent=10.0, lift_cabin_max_side_mm=1100.0)
    f = check_project(p)
    keys = [k for k, _k, _f in whatif.knobs_for(p, f)]
    assert "ramp_slope_percent" in keys and "lift_cabin_max_side_mm" in keys
    q, f2 = whatif.simulate(p, {"ramp_slope_percent": 5.0, "lift_cabin_max_side_mm": 2100})
    assert isinstance(q.lift_cabin_max_side_mm, float)
    assert not [x for x in f2 if x.status == VIOLATION]
    assert p.ramp_slope_percent == 10.0  # исходный проект не меняется
