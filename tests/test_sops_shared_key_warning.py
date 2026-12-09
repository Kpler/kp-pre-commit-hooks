import json
from pathlib import Path

import pytest

from kp_pre_commit_hooks.sops_shared_key_warning import main

SHARED_KEY = "arn:aws:kms:eu-west-1:111111111111:key/11111111-1111-1111-1111-111111111111"
OWN_KEY = "arn:aws:kms:eu-west-1:222222222222:key/22222222-2222-2222-2222-222222222222"


def sops_binary(*arns: str) -> str:
    """A SOPS-encrypted file in the binary/JSON format (values are fake)."""
    return json.dumps(
        {"data": "ENC[AES256_GCM,data:xxxx,type:str]", "sops": {"kms": [{"arn": arn} for arn in arns], "mac": "ENC[x]"}}
    )


def sops_yaml(*arns: str) -> str:
    kms = "".join(f"        - arn: {arn}\n          enc: xxxx\n" for arn in arns)
    return f"password: ENC[AES256_GCM,data:xxxx,type:str]\nsops:\n    kms:\n{kms}    mac: ENC[x]\n"


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    return tmp_path


def write(path: Path, text: str) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return str(path.relative_to(Path.cwd()))


def test_admin_stack_on_shared_key_listed_first(repo: Path, capsys: pytest.CaptureFixture) -> None:
    write(repo / "stacks/idp/main.tf", 'terraform {\n  required_providers {\n    okta = { source = "okta/okta" }\n  }\n}\n')
    write(repo / "stacks/app/main.tf", 'provider "aws" {}\n')
    app = write(repo / "stacks/app/config/secrets/dev.tfvars.enc", sops_binary(SHARED_KEY))
    idp = write(repo / "stacks/idp/config/secrets/prod.tfvars.enc", sops_binary(SHARED_KEY, OWN_KEY))

    assert main(["--shared-key", "11111111-1111-1111-1111-111111111111", app, idp]) == 0

    out = capsys.readouterr().out
    assert "WARNING: 2 SOPS file(s)" in out
    assert out.index(idp) < out.index(app)
    assert f"{idp} [administrative stack: okta]" in out
    assert f"  - {app}\n" in out


def test_dedicated_key_and_plain_files_are_silent(repo: Path, capsys: pytest.CaptureFixture) -> None:
    own = write(repo / "config/secrets/prod.tfvars.enc", sops_yaml(OWN_KEY))
    plain = write(repo / "config/secrets/notes.enc", f"not a sops file, mentions {SHARED_KEY}")

    assert main(["--shared-key", SHARED_KEY, own, plain]) == 0

    assert capsys.readouterr().out == ""


def test_yaml_format_and_sops_config(repo: Path, capsys: pytest.CaptureFixture) -> None:
    secret = write(repo / "connections/prod.encrypted.yaml", sops_yaml(SHARED_KEY))
    config = write(repo / ".sops.yaml", f'creation_rules:\n  - kms: "{SHARED_KEY}+arn:aws:iam::111111111111:role/r"\n')

    assert main(["--shared-key", SHARED_KEY, secret, config]) == 0

    out = capsys.readouterr().out
    assert f"  - {secret}\n" in out
    assert f"{config}: a creation rule still encrypts new secrets with a shared key" in out


def test_never_fails(repo: Path, capsys: pytest.CaptureFixture) -> None:
    assert main([]) == 0
    assert "no --shared-key configured" in capsys.readouterr().out

    binary = repo / "blob.enc"
    binary.write_bytes(b"\xff\xfe\x00sops:\n")
    assert main(["--shared-key", SHARED_KEY, str(binary), "missing.enc"]) == 0
    assert main(["--unknown-option"]) == 0
