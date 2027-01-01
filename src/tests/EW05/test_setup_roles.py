from tectum.audit.training_setup import ALL_ROLES, ROLES, _entry


def test_roster_supports_both_languages_and_existing_codes():
    for role, pair in zip(ALL_ROLES, ROLES, strict=True):
        for label in (*pair, role):
            assert _entry("NPS-Petrov " + label + " 104") == ["NPS-Petrov", role, "104"]
    assert _entry("NPS-Petrov Unknown role 104")[1] not in ALL_ROLES
