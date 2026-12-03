"""`fedora-glass report`: a bug report with nothing in it that names the person."""
from __future__ import annotations

import json
import socket

import pytest

from fedoraglass import __main__ as cli, report
from fedoraglass.env import RunResult


def _entry(msg, ident="gnome-shell", ts=1_700_000_000_000_000):
    return json.dumps({"MESSAGE": msg, "SYSLOG_IDENTIFIER": ident, "__REALTIME_TIMESTAMP": str(ts)})


@pytest.fixture
def private(fake_env, monkeypatch):
    """A PC whose owner is 'zelda' on host 'hyrule-pc', with a wallpaper in the home folder."""
    home = fake_env.home
    wall = f"{home}/Pictures/Secret Holiday.jpg"
    monkeypatch.setattr(report, "_user_name", lambda: "zelda")
    monkeypatch.setattr(socket, "gethostname", lambda: "hyrule-pc.example.net")
    fake_env.gs[("org.gnome.desktop.background", None)] = {"picture-uri": f"'file://{wall}'", "picture-uri-dark": f"'file://{wall}'"}
    fake_env.gs[("org.gnome.shell", None)] = {"enabled-extensions": "['liquid-glass@djshiye.github.io', 'dash-to-panel@jderose9.github.com']"}
    lines = [
        _entry(f"liquid-glass@djshiye.github.io: could not read {home}/Pictures/Secret Holiday.jpg for zelda"),
        _entry("mail zelda@example.com sent to hyrule-pc by liquid-glass"),
        _entry("unrelated line about nothing"),
        _entry("fedora-glass: apply finished", ident="fedora-glass"),
    ]
    real_run = fake_env.run

    def run(argv, timeout=30):
        if argv[0] == "journalctl":
            return RunResult(0, "\n".join(lines) + "\n", "")
        if argv[0] == "gnome-shell":
            return RunResult(0, "GNOME Shell 50.1\n", "")
        if argv[0] == "gdbus":
            return RunResult(0, "(uint32 3, [...], [(0, 0, 1.25, uint32 0, true, [('eDP-1', 'X', 'Y', 'SERIAL123')], {}), (2000, 0, 1.0, uint32 0, false, [('HDMI-1', 'A', 'B', 'S2')], {})], {})", "")
        return real_run(argv, timeout)
    fake_env.run = run
    return fake_env


def test_report_has_versions_extensions_scales_and_log_lines(private):
    text = report.build(private)
    assert "Fedora Glass: " in text and "GNOME Shell: 50.1" in text
    assert "dash-to-panel@jderose9.github.com" in text and "liquid-glass@djshiye.github.io" in text
    assert "Monitor scales: 1.25, 1.0" in text
    assert "apply finished" in text and "unrelated line" not in text


def test_report_never_names_the_person(private):
    text = report.build(private)
    for secret in ("zelda", "hyrule", "Secret Holiday", "example.com", str(private.home), "SERIAL123"):
        assert secret not in text, secret
    assert "~/Pictures" not in text or "Secret" not in text
    assert "<user>" in text and "<email>" in text and "<host>" in text


def test_report_keeps_only_the_last_50_log_lines(private):
    many = "\n".join(_entry(f"liquid-glass line {i}") for i in range(120)) + "\n"
    run = private.run
    private.run = lambda argv, timeout=30: RunResult(0, many, "") if argv[0] == "journalctl" else run(argv, timeout)
    text = report.build(private)
    assert "liquid-glass line 119" in text and "liquid-glass line 70" in text
    assert "liquid-glass line 69" not in text and text.count("liquid-glass line") == 50


def test_report_survives_missing_tools(fake_env, monkeypatch):
    fake_env.which = lambda name: None
    fake_env.run = lambda argv, timeout=30: RunResult(127, "", "not found")
    text = report.build(fake_env)
    assert "journalctl is not available" in text and "GNOME Shell: unknown" in text


def test_report_leaves_out_free_text_settings(fake_env, tmp_path):
    from fedoraglass import settings as settings_mod
    s = settings_mod.Settings(lock_message="Call mum on 555-0100", lock_greeting=True, frost=0.9)
    path = tmp_path / "s.json"
    settings_mod.save(s, path, backup=False)
    text = report.build(fake_env, path)
    assert "Call mum" not in text and "lock_message" not in text
    assert "lock_greeting = True" in text and "frost = 0.9" in text


def test_the_command_prints_it(monkeypatch, capsys):
    monkeypatch.setattr(report, "build", lambda *a, **k: "REPORT\n")
    assert cli.main(["report"]) == 0
    assert capsys.readouterr().out == "REPORT\n"


def test_scrubber_takes_every_home_spelling_and_run_user_paths():
    s = report.Scrubber(__import__("pathlib").Path("/home/zelda"), "zelda", "box", ["/mnt/pics/a b.png"])
    out = s("/home/zelda/.config/x /home/other/y /run/user/1000/bus zelda box a b /mnt/pics/a b.png")
    assert "zelda" not in out and "/home/other" not in out and "1000" not in out and "pics" not in out


def test_extension_uuids_are_kept_but_not_the_names_inside_them():
    """UUIDs are no secret and stay whole, unless one carries the user or host name."""
    s = report.Scrubber(__import__("pathlib").Path("/home/zelda"), "zelda", "box-pc",
                        keep=["dash-to-panel@jderose9.github.com", "clock@zelda.box-pc"])
    out = s("on: dash-to-panel@jderose9.github.com clock@zelda.box-pc")
    assert "dash-to-panel@jderose9.github.com" in out
    assert "zelda" not in out and "box-pc" not in out and "clock@<user>.<host>" in out
