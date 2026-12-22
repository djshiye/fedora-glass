"""The command line under the Glass menu in Quick Settings: `fedora-glass apply --look NAME`,
`--back` and `--forward`, and `fedora-glass looks`. They use the app's own rules (saved looks,
the way back, which look is on the desktop), so the menu and the app never disagree."""
from __future__ import annotations

import json

import pytest

from fedoraglass import __main__ as cli
from fedoraglass import looks
from fedoraglass import settings as settings_mod
from fedoraglass.engine import Engine, Result
from fedoraglass.settings import Settings
from fedoraglass.targets.gtk import Gtk3, Gtk4


def _use(monkeypatch, fake_env):
    eng = Engine(fake_env, [Gtk3(), Gtk4()])
    monkeypatch.setattr(cli, "_engine", lambda: eng)
    return eng


def _library() -> looks.Library:
    return looks.Library(looks.looks_dir())


def _json(capsys) -> dict:
    lines = [x for x in capsys.readouterr().out.splitlines() if x.strip()]
    return json.loads(lines[-1])


def _start(monkeypatch, fake_env, frost=0.3):
    """A desktop wearing a look someone applied, and two saved looks whose names have a
    space, letters beyond ASCII and a sign."""
    _use(monkeypatch, fake_env)
    lib = _library()
    violet = lib.save("Abend Violett ✨", Settings(frost=0.62, tint="#5b3f8f", radius=14))
    blue = lib.save("Été bleu", Settings(frost=0.18, tint="#2f5d8a", radius=8))
    assert cli.main(["apply", "--frost", str(frost)]) == 0
    return violet, blue


def test_a_saved_look_by_its_name_with_spaces_and_unicode(fake_env, monkeypatch, capsys):
    violet, _blue = _start(monkeypatch, fake_env)
    capsys.readouterr()
    assert cli.main(["apply", "--look", "abend violett ✨"]) == 0, "any case, as typed"
    s = settings_mod.load()
    assert s.frost == pytest.approx(0.62) and s.tint == "#5b3f8f" and s.radius == 14
    assert "✓" in capsys.readouterr().out, "the usual lines, one per part"
    # The way back is the look that was on the desktop before, as after an Apply in the app.
    p = settings_mod.load_previous()
    assert p is not None and p.settings.frost == pytest.approx(0.3) and p.forward is False


def test_a_saved_look_by_its_id_as_the_menu_passes_it(fake_env, monkeypatch, capsys):
    _violet, blue = _start(monkeypatch, fake_env)
    assert blue == "ete-bleu"
    capsys.readouterr()
    assert cli.main(["apply", "--look", blue, "--json"]) == 0
    out = _json(capsys)
    assert out == {"outcome": "applied", "logout": False, "failed": [], "message": ""}
    assert settings_mod.load().frost == pytest.approx(0.18)


def test_a_look_that_isnt_there_changes_nothing_and_says_which_there_are(fake_env, monkeypatch, capsys):
    _start(monkeypatch, fake_env)
    before = settings_mod.settings_path().read_bytes()
    capsys.readouterr()
    assert cli.main(["apply", "--look", "Nachtblau", "--json"]) == 2
    got = capsys.readouterr()
    out = json.loads(got.out.strip().splitlines()[-1])
    assert out["outcome"] == "refused"
    assert "Nachtblau" in got.err and "Abend Violett ✨" in got.err and "Été bleu" in got.err
    assert settings_mod.settings_path().read_bytes() == before, "settings.json not touched"
    assert settings_mod.load_previous() is None


def test_a_name_with_control_characters_is_not_echoed_raw(fake_env, monkeypatch, capsys):
    _start(monkeypatch, fake_env)
    capsys.readouterr()
    assert cli.main(["apply", "--look", "evil\x1b[2Jname"]) == 2
    assert "\x1b" not in capsys.readouterr().err


def test_a_damaged_look_file_is_named_not_taken_for_a_typo(fake_env, monkeypatch, capsys):
    _start(monkeypatch, fake_env)
    (looks.looks_dir() / "broken.json").write_text("{not json")
    (looks.looks_dir() / "huge.json").write_bytes(b" " * (looks.LOOK_MAX + 10))
    capsys.readouterr()
    assert cli.main(["apply", "--look", "broken"]) == 2
    err = capsys.readouterr().err
    assert "broken.json" in err and "readable JSON" in err
    assert cli.main(["apply", "--look", "huge"]) == 2
    assert "too big" in capsys.readouterr().err
    # The good looks still work, and the list leaves the damaged ones out (as the app does).
    assert cli.main(["looks", "--json"]) == 0
    assert [x["name"] for x in _json(capsys)["looks"]] == ["Abend Violett ✨", "Été bleu"]


def test_back_and_forward_take_turns_as_the_apps_go_back_does(fake_env, monkeypatch, capsys):
    violet, _blue = _start(monkeypatch, fake_env)
    assert cli.main(["apply", "--look", violet]) == 0
    assert cli.main(["apply", "--forward"]) == 2, "nothing to go forward to yet"
    assert cli.main(["apply", "--back"]) == 0
    assert settings_mod.load().frost == pytest.approx(0.3)
    p = settings_mod.load_previous()
    assert p.forward is True and p.settings.frost == pytest.approx(0.62), "the way forward is the look left"
    capsys.readouterr()
    assert cli.main(["apply", "--back", "--json"]) == 2, "already went back: no second step back"
    assert _json(capsys)["outcome"] == "refused"
    assert cli.main(["apply", "--forward"]) == 0
    assert settings_mod.load().frost == pytest.approx(0.62)
    p = settings_mod.load_previous()
    assert p.forward is False and p.settings.frost == pytest.approx(0.3)


def test_back_keeps_this_pcs_own_choices_saved_since(fake_env, monkeypatch):
    violet, _blue = _start(monkeypatch, fake_env)
    assert cli.main(["apply", "--look", violet]) == 0
    s = settings_mod.load()
    settings_mod.save(Settings(**{**s.__dict__, "undo_on_remove": False}), applied_at=settings_mod.applied_at())
    assert cli.main(["apply", "--back"]) == 0
    assert settings_mod.load().undo_on_remove is False, "removal choice is not part of a look"


def test_nothing_to_go_back_to_before_any_apply(fake_env, monkeypatch, capsys):
    _use(monkeypatch, fake_env)
    assert cli.main(["apply", "--back"]) == 2
    assert "no earlier look" in capsys.readouterr().err


def test_the_first_apply_keeps_no_way_back_to_the_defaults(fake_env, monkeypatch):
    _use(monkeypatch, fake_env)
    lib = _library()
    look = lib.save("Mine", Settings(frost=0.9))
    assert cli.main(["apply", "--look", look]) == 0
    assert settings_mod.load_previous() is None, "the defaults of a first start were never applied"


def test_the_same_look_twice_keeps_the_way_back(fake_env, monkeypatch):
    violet, _blue = _start(monkeypatch, fake_env)
    assert cli.main(["apply", "--look", violet]) == 0
    assert cli.main(["apply", "--look", violet]) == 0
    p = settings_mod.load_previous()
    assert p is not None and p.settings.frost == pytest.approx(0.3)


@pytest.mark.parametrize("extra", [["--only", "gtk4"], ["--frost", "0.5"], ["--preset", "Solid"], ["--scheme", "dark"]])
def test_a_whole_look_does_not_go_with_parts_of_one(fake_env, monkeypatch, capsys, extra):
    violet, _blue = _start(monkeypatch, fake_env)
    before = settings_mod.settings_path().read_bytes()
    assert cli.main(["apply", "--look", violet, *extra]) == 2
    assert cli.main(["apply", "--back", *extra]) == 2
    assert settings_mod.settings_path().read_bytes() == before


def test_look_back_and_forward_are_one_choice(fake_env, monkeypatch):
    _use(monkeypatch, fake_env)
    with pytest.raises(SystemExit) as e:
        cli.main(["apply", "--back", "--forward"])
    assert e.value.code == 2


def test_an_apply_that_stops_puts_the_look_before_back(fake_env, monkeypatch, capsys):
    """Nothing changed on the desktop: settings.json must say the look it shows, or the
    watcher would put the look that failed on at the next switch between dark and light."""
    violet, _blue = _start(monkeypatch, fake_env)
    eng = cli._engine()
    before_at = settings_mod.applied_at()
    monkeypatch.setattr(eng, "apply", lambda s, only=None: [Result("backup", "Backup", "failed", "can't read the backup")])
    capsys.readouterr()
    assert cli.main(["apply", "--look", violet, "--json"]) == 1
    out = _json(capsys)
    assert out["outcome"] == "stopped" and "backup" in out["message"]
    assert settings_mod.load().frost == pytest.approx(0.3), "the look before is back in settings.json"
    assert settings_mod.applied_at() == pytest.approx(before_at, abs=1), "and keeps its own time"
    assert settings_mod.load_previous() is None, "no way back to a look that never left"

    def boom(s, only=None):
        raise RuntimeError("disk on fire")
    monkeypatch.setattr(eng, "apply", boom)
    assert cli.main(["apply", "--back"]) == 2
    assert cli.main(["apply", "--look", violet, "--json"]) == 1
    assert _json(capsys)["outcome"] == "stopped"
    assert settings_mod.load().frost == pytest.approx(0.3)


def test_some_parts_failing_is_said_and_the_rest_counts(fake_env, monkeypatch, capsys):
    violet, _blue = _start(monkeypatch, fake_env)
    eng = cli._engine()
    real = eng.apply

    def half(s, only=None):
        return [*real(s, only=only)[:1], Result("gtk4", "GTK 4 apps", "failed", "no room")]
    monkeypatch.setattr(eng, "apply", half)
    capsys.readouterr()
    assert cli.main(["apply", "--look", violet, "--json"]) == 1
    out = _json(capsys)
    assert out["outcome"] == "partly" and out["failed"] == ["GTK 4 apps"]
    assert settings_mod.load().frost == pytest.approx(0.62), "the look is on the parts that took it"
    assert settings_mod.load_previous() is not None, "and Go back is there, as in the app"


def test_json_says_when_a_log_out_finishes_it(fake_env, monkeypatch, capsys):
    violet, _blue = _start(monkeypatch, fake_env)
    import fedoraglass.engine as engine_mod
    monkeypatch.setattr(engine_mod, "glass_after_apply", lambda eng, wanted: (False, True))
    capsys.readouterr()
    assert cli.main(["apply", "--look", violet, "--json"]) == 0
    assert _json(capsys) == {"outcome": "applied", "logout": True, "failed": [], "message": ""}


def test_looks_marks_the_one_on_the_desktop_and_where_go_back_leads(fake_env, monkeypatch, capsys):
    violet, blue = _start(monkeypatch, fake_env, frost=0.45)
    capsys.readouterr()
    assert cli.main(["looks", "--json"]) == 0
    now = _json(capsys)
    assert now["applied"] is True and now["step"] is None
    assert [x["current"] for x in now["looks"]] == [False, False]
    assert [x["id"] for x in now["presets"]] == list(settings_mod.PRESETS)
    assert {x["id"]: x["current"] for x in now["presets"]}["Balanced"] is True, "frost 0.45 is the default glass"
    assert cli.main(["apply", "--look", violet]) == 0
    assert cli.main(["apply", "--look", blue]) == 0
    capsys.readouterr()
    assert cli.main(["looks", "--json"]) == 0
    now = _json(capsys)
    assert {x["id"]: x["current"] for x in now["looks"]} == {violet: False, blue: True}
    assert now["step"]["kind"] == "back" and now["step"]["to"] == "Abend Violett ✨"
    assert now["step"]["when"].startswith("today at ")
    assert cli.main(["apply", "--back"]) == 0
    capsys.readouterr()
    assert cli.main(["looks", "--json"]) == 0
    now = _json(capsys)
    assert {x["id"]: x["current"] for x in now["looks"]} == {violet: True, blue: False}
    assert now["step"]["kind"] == "forward" and now["step"]["to"] == "Été bleu"
    # For a person: the same, readable.
    assert cli.main(["looks"]) == 0
    text = capsys.readouterr().out
    assert "✓ Abend Violett ✨" in text and "fedora-glass apply --forward" in text


def test_looks_marks_nothing_before_a_look_is_applied_or_after_restore(fake_env, monkeypatch, capsys):
    eng = _use(monkeypatch, fake_env)
    _library().save("Mine", Settings())
    assert cli.main(["looks", "--json"]) == 0
    now = _json(capsys)
    assert now["applied"] is False and not any(x["current"] for x in now["looks"] + now["presets"])
    assert cli.main(["apply"]) == 0
    eng.revert()
    capsys.readouterr()
    assert cli.main(["looks", "--json"]) == 0
    assert _json(capsys)["applied"] is False, "Restore original took the look away"


def test_preset_names_come_in_the_sessions_language(fake_env, monkeypatch, capsys):
    from fedoraglass import i18n
    _use(monkeypatch, fake_env)
    i18n.reset("de")
    try:
        assert cli.main(["looks", "--json"]) == 0
    finally:
        i18n.reset()
    names = {x["id"]: x["name"] for x in _json(capsys)["presets"]}
    assert names["Balanced"] == "Ausgewogen" and names["Clear"] == "Klar", "the preset's Clear, not another one"
