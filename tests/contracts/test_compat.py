from strata.contracts.compat import ChangeKind, ColumnSnapshot, ContractSnapshot, diff
from strata.contracts.types import LogicalType as T


def snap(columns, key=("id",), event_time=None):
    return ContractSnapshot(
        name="test.x",
        version=1,
        key=key,
        event_time=event_time,
        columns={name: ColumnSnapshot(t, n) for name, (t, n) in columns.items()},
    )


BASE = {"id": (T.STRING, False), "size": (T.INTEGER, True)}


def kinds(report):
    return {change.kind for change in report.changes}


def test_identical_is_compatible_with_no_changes():
    report = diff(snap(BASE), snap(BASE))
    assert report.compatible
    assert report.changes == ()


def test_adding_a_nullable_field_is_compatible():
    report = diff(snap(BASE), snap({**BASE, "colour": (T.STRING, True)}))
    assert report.compatible
    assert kinds(report) == {ChangeKind.FIELD_ADDED_NULLABLE}


def test_relaxing_nullability_is_compatible():
    report = diff(snap(BASE), snap({**BASE, "id": (T.STRING, True)}))
    assert report.compatible


def test_breaking_changes():
    cases = {
        ChangeKind.FIELD_REMOVED: snap({"id": (T.STRING, False)}),
        ChangeKind.TYPE_CHANGED: snap({**BASE, "size": (T.FLOAT, True)}),
        ChangeKind.NULLABILITY_TIGHTENED: snap({**BASE, "size": (T.INTEGER, False)}),
        ChangeKind.FIELD_ADDED_REQUIRED: snap({**BASE, "colour": (T.STRING, False)}),
        ChangeKind.KEY_CHANGED: snap(BASE, key=("id", "size")),
        ChangeKind.EVENT_TIME_CHANGED: snap(BASE, event_time="size"),
    }
    for kind, new in cases.items():
        report = diff(snap(BASE), new)
        assert not report.compatible, kind
        assert kind in {c.kind for c in report.breaking}


def test_snapshot_round_trips_through_dict():
    original = snap(BASE, event_time=None)
    assert ContractSnapshot.from_dict(original.to_dict()) == original


def test_change_renders_readably():
    report = diff(snap(BASE), snap({"id": (T.STRING, False)}))
    assert str(report.changes[0]) == "[BREAKING] field_removed 'size': was integer"
