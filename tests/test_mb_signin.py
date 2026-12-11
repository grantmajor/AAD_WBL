import importlib.util
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "signin", Path(__file__).resolve().parents[1] / "deploy" / "dev2" / "mb-signin" / "signin.py"
)
signin = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(signin)


def test_pid_from_email_accepts_vt_addresses():
    assert signin.pid_from_email("jdoe@vt.edu") == "jdoe"
    assert signin.pid_from_email(" Asmith1@VT.EDU ") == "asmith1"


def test_pid_from_email_rejects_other_input():
    for value in (None, "", "jdoe", "x@gmail.com", "../etc@vt.edu", "a/b@vt.edu", "@vt.edu"):
        assert signin.pid_from_email(value) is None


def test_safe_redirect_keeps_site_paths():
    assert signin.safe_redirect("/dashboard/2?tab=3") == "/dashboard/2?tab=3"


def test_safe_redirect_blocks_offsite_and_loops():
    for value in (None, "", "https://evil.example", "//evil.example", "/\\evil", "/_mb/signin", "/_gate/login", "/auth/login"):
        assert signin.safe_redirect(value) == "/"


def test_password_for_reads_only_named_file(tmp_path, monkeypatch):
    monkeypatch.setattr(signin, "SIGNIN_DIR", tmp_path)
    (tmp_path / "bjones").write_text("secret\n")
    assert signin.password_for("bjones") == "secret"
    assert signin.password_for("nobody") is None


def test_target_from_path():
    assert signin.target_from_path("/_mb/signin/dashboard/2?tab=3") == "/dashboard/2?tab=3"
    assert signin.target_from_path("/_mb/signin") == "/"
    assert signin.safe_redirect(signin.target_from_path("/_mb/signin//evil.example")) == "/"
