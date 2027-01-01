import pytest


def test_lookup_does_not_normalize_tags_or_guids():
    from tectum.audit.model_link import verify
    model={"NPS-T1":dict(guid="G",tag="P-1",meta={"RecordId":"NPS-T1","Module":"M01"},
                attributes={"Температура":"25"},equipment={})}
    values={"RecordId":"NPS-T1","Module":"M01","EDWall_Properties.Температура":"25"}
    fact=dict(elementId="G",tag="P-1",attributes=values)
    assert verify(fact,model)=="NPS-T1"
    for changed in [dict(fact,tag="P-1 "),dict(fact,elementId="g"),
                    dict(fact,attributes=dict(values,Module="M02"))]:
        with pytest.raises(PermissionError):
            verify(changed,model)
    with pytest.raises(PermissionError):
        verify(fact,{**model,"NPS-T2":dict(model["NPS-T1"],guid="G2")})


def test_documents_are_not_model_properties():
    from tectum.audit.model_link import allowed
    names=allowed([{"attrs":{"Heat":"25"},"eqattrs":{"Power":"2"}}])
    assert {"EDWall_Properties.Heat","EDWall_Equipment.Power"}<=names
    assert not {"file","page","url","links","PDF","table","EDWall_Properties.Other"} & names
