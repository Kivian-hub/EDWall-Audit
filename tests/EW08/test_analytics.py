import pytest
from tectum.audit.analytics import aggregate


def test_group_counts_and_trace():
    raw = b"id;category;unit;x\n01;A;kg;2.8\n02;A;kg;0.1\n01;A;kg;2.8\n03;A;m;1.1\n"
    request = dict(group="category", filter={}, key=["id"], measure="x", unit="unit")
    result = aggregate(raw, request)
    assert result["groups"] == [{"label": "A", "unit": "kg", "value": "2.9", "rows": [2, 3]},
                                {"label": "A", "unit": "m", "value": "1.1", "rows": [5]}]
    assert result["sources"][2]["id"] == "01"
    assert aggregate(raw, dict(request, filter={"id": "03"}))["count"] == 1
    with pytest.raises(PermissionError):
        aggregate(raw + b"01;A;kg;2.9\n", request)
    with pytest.raises(PermissionError):
        aggregate(raw, dict(request, unit=None))



def test_unit_comma_is_not_the_delimiter():
    raw = b"ID;X, m;Y, m\n001;3;4\n002;3;6"
    data = aggregate(raw, dict(group="X, m", filter={}, key=["ID"], measure=None, unit=None))
    assert data["groups"][0]["value"] == "2"
