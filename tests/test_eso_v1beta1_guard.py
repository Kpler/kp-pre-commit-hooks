from pathlib import Path

from kp_pre_commit_hooks.gitops_values_validation import GitOpsRepository


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)


def chart(version: str) -> str:
    return (
        "apiVersion: v2\nname: svc\nversion: 0.1.0\ndependencies:\n"
        f"  - name: platform-managed-chart\n    version: {version}\n    repository: https://example.com/charts\n"
    )


def test_hardcoded_v1beta1_external_secret_is_an_error(tmp_path: Path) -> None:
    # GIVEN a manifest and a template that hardcode the removed API, and one that uses v1
    write(tmp_path / "gitops/app/svc/templates/secret.yaml", "---\napiVersion: external-secrets.io/v1beta1\nkind: ExternalSecret\n")
    write(tmp_path / "charts/addon/templates/_es.tpl", "kind: ClusterSecretStore\napiVersion: 'external-secrets.io/v1alpha1'  # old\n")
    write(tmp_path / "gitops/app/svc/templates/ok.yaml", "apiVersion: external-secrets.io/v1\nkind: ExternalSecret\n")
    write(tmp_path / "README.md", "apiVersion: external-secrets.io/v1beta1\n")

    # WHEN
    errors = GitOpsRepository(tmp_path).validate_no_legacy_external_secrets_api()

    # THEN only the two YAML/template files are reported, with their line numbers
    assert sorted(error.location for error in errors) == [
        "charts/addon/templates/_es.tpl:2",
        "gitops/app/svc/templates/secret.yaml:2",
    ]
    assert all("external-secrets.io/v1" in error.hint for error in errors)


def test_v1_external_secret_passes(tmp_path: Path) -> None:
    write(tmp_path / "gitops/app/svc/templates/ok.yaml", 'apiVersion: "external-secrets.io/v1"\nkind: ExternalSecret\n')

    assert GitOpsRepository(tmp_path).validate_no_legacy_external_secrets_api() == []


def test_chart_pins_older_than_0_1_355_are_listed_per_env(tmp_path: Path) -> None:
    # GIVEN prod on an old chart and dev overridden to a new one
    service = tmp_path / "gitops/app/svc"
    write(service / "Chart.yaml", chart("0.1.169"))
    write(service / "Chart-dev.yaml", chart("0.1.384"))
    write(service / "values-dev-main.yaml", "{}\n")
    write(service / "values-prod-main.yaml", "{}\n")
    write(service / "values-prod-replica.yaml", "{}\n")

    # WHEN
    pins = GitOpsRepository(tmp_path).find_pmc_without_external_secrets_v1()

    # THEN prod is listed once, dev is not
    assert [pin.location for pin in pins] == ["gitops/app/svc/Chart.yaml (prod)"]
    assert "0.1.384" in pins[0].hint
    assert "0.1.169" in pins[0].message


def test_chart_pin_at_0_1_355_passes(tmp_path: Path) -> None:
    service = tmp_path / "gitops/app/svc"
    write(service / "Chart.yaml", chart("0.1.355"))
    write(service / "values-prod-main.yaml", "{}\n")

    assert GitOpsRepository(tmp_path).find_pmc_without_external_secrets_v1() == []


def test_dev_pin_points_at_chart_dev_yaml(tmp_path: Path) -> None:
    service = tmp_path / "gitops/app/svc"
    write(service / "Chart.yaml", chart("0.1.384"))
    write(service / "Chart-dev.yaml", chart("0.1.300"))
    write(service / "values-dev-main.yaml", "{}\n")

    pins = GitOpsRepository(tmp_path).find_pmc_without_external_secrets_v1()

    assert [pin.location for pin in pins] == ["gitops/app/svc/Chart-dev.yaml (dev)"]
