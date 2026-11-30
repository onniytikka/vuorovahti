from app.models import EventKind, VisitEvent
from app.services.history import latest_by_visit


def test_latest_by_visit_takes_the_first_of_a_newest_first_list():
    newest = VisitEvent(visit_id=1, kind=EventKind.REASSIGNED)
    older = VisitEvent(visit_id=1, kind=EventKind.REASSIGNED)
    other_kind = VisitEvent(visit_id=2, kind=EventKind.CLEANER_ABSENT)

    latest = latest_by_visit([newest, other_kind, older], EventKind.REASSIGNED)

    assert latest == {1: newest}
