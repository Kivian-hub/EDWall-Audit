from tectum.audit.training_setup import ALL_ROLES, ROLES, _entry


def test_roster_supports_both_languages_and_existing_codes():
    for role, pair in zip(ALL_ROLES, ROLES, strict=True):
        for label in (*pair, role):
            assert _entry("NPS-Petrov " + label + " 104") == ["NPS-Petrov", role, "104"]
    assert _entry("NPS-Petrov Unknown role 104")[1] not in ALL_ROLES


def test_training_teams_are_disjoint_and_editable_before_enrolment():
    from tectum.audit.training_setup import training_team

    seen = set()
    for project in ("Plant", "Port"):
        rows = [_entry(line) for line in training_team(project).splitlines()]
        accounts = {name: role for name, role, _ in rows}
        assert len(rows) == len(accounts) == len({row[2] for row in rows}) == 31
        assert not seen.intersection(accounts)
        seen.update(accounts)
        assert set(accounts.values()) == set(ALL_ROLES)
        for name in ("R03-Intake", "R05-Access", "R17-Ops", "R02-independent", "R10B", "R11-A", "R11-B"):
            assert accounts[project + "-" + name] == name[:3]


def test_windows_inventory_pins_project_and_rejects_replacement(tmp_path):
    from hashlib import sha256
    import pytest
    from tectum.audit.windows_projects import project_options

    folder = tmp_path / "Projects"
    folder.mkdir()
    site = tmp_path / "Plant"
    (site / "13_Audit").mkdir(parents=True)
    description = site / "13_Audit/descriptor.json"
    data = b'{"project":"Plant","scope":"R03-CHECK","format":"audit-source-1"}'
    description.write_bytes(data)
    inventory = site / "SHA256SUMS.txt"
    line = sha256(data).hexdigest() + "  13_Audit/descriptor.json\n"
    inventory.write_text(line, encoding="utf-8")
    db, args, pin = project_options(inventory, folder, True)
    assert args == ["--db", str(db), "--project", "Plant", "--scope", "R03-CHECK"]
    assert pin == sha256(inventory.read_bytes()).hexdigest() and db.parent == folder
    assert not db.exists()
    with pytest.raises(ValueError):
        project_options(inventory, folder, False)
    db.write_bytes(b"existing")
    assert project_options(inventory, folder, False) == (db, args, pin)
    with pytest.raises(FileExistsError):
        project_options(inventory, folder, True)
    inventory.write_text(line + "f" * 64 + "  extra.csv\n", encoding="utf-8")
    with pytest.raises(ValueError):
        project_options(inventory, folder, False)
    with pytest.raises(FileExistsError):
        project_options(inventory, folder, True)
    for text in ("", "invalid", line + line, line.replace("13_Audit", "other")):
        inventory.write_text(text, encoding="utf-8")
        with pytest.raises(ValueError):
            project_options(inventory, folder, True)
    inventory.write_text(line, encoding="utf-8")
    description.write_bytes(data + b" ")
    with pytest.raises(ValueError):
        project_options(inventory, folder, False)
    description.write_bytes(data)
    moved = site.rename(tmp_path / "Port")
    with pytest.raises(ValueError):
        project_options(moved / inventory.name, folder, True)
    with pytest.raises(ValueError):
        project_options(moved / "13_Audit/descriptor.json", folder, True)
    assert db.read_bytes() == b"existing"
