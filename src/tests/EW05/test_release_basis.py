import pytest


def test_pending_serial_requires_exact_reply():
    from tectum.audit.release_basis import evidence
    case = {"after":{"ID":"T1","Изделие":"E1","Значение":"SN1","Поле":"A3","Решение":"D1"},
            "model":"G1","decision":{"ID":"D1","Вариант 2":"SN1","Тег":"P-1","Владелец":"R06",
                "Состояние":"На проверке","Принятое значение":""}}
    item = dict(objectId="T1",equipment="E1",tag="P-1",serial="SN1",globalId="G1",
                history=dict(events=dict(vendor="V",request="Q",engineering="E")),supplier="V02",
                document="passport.pdf",documentSha256="a"*64,row="S1",page=1)
    proof = evidence(case,[("release",item)])
    assert proof["value"]=="SN1" and proof["vendor"]=="V"
    for pairs in [[],[("release",item)]*2]+[[("release",dict(item,**{k:"x"}))]
            for k in ("objectId","equipment","tag","serial","globalId")]:
        with pytest.raises(PermissionError):
            evidence(case,pairs)


def test_review_requires_explicit_choice():
    from tectum.audit.release_basis import confirm
    proof = [{"id":"D1","value":"SN-000690-02","vendor":"V"}]
    assert confirm(proof,"SN-000690-02")==proof
    for invalid in ("","SN-000690-02-R","sn-000690-02","SN-000690-02 "):
        with pytest.raises(PermissionError):
            confirm(proof,invalid)
