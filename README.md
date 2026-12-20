pre-commit-hooks
================

Some out-of-the-box hooks for [pre-commit](https://github.com/pre-commit/pre-commit), and
a github action to easily run all kind of hooks from github CI.

### Using pre-commit-hooks with pre-commit

Add this to your `.pre-commit-config.yaml`

```yaml
    -   repo: https://github.com/Kpler/kp-pre-commit-hooks.git
        rev: v0.0.7  # Use the ref you want to point at
        hooks:
        -   id: check-branch-linearity
        -   id: check-branch-name
        -   id: no-ephemeral-links
            exclude: '\.md$'
```

### Hooks available

#### `check-branch-linearity`
Simply check that your branch doesn't not contain any merge compare to a target branch, `main` by default.
It's a pre-push hook and will always run

To configure the target branch:
```yaml
    hooks:
    -   id: check-branch-linearity
        args: [targetbranch]
```

#### `check-branch-name`
Check that branch name is less than 70 characters
It's a pre-push hook and will always run

#### `no-ephemeral-links`
Time is fleeting, we change services.
Consequently to keep the code futureproof we don't
want links to ephemeral thrid party stuff (slack, clubhouse, atlassian)

#### `fastapi-generate-openapi-specification`
Generate the Open API spec from a Fast API. If it has changed, write the new one and fails. If not, succeeds.

#### `kafka-check-schemas`

Check that the Kafka schemas present in the `schemas/` folder are consistent with the code.

This hook currently only supports the `scala` language for now and relies on the presence of the `sbt generateKafkaSchemas` command to re-generate and compare the schemas.

The implementation of the `generateKafkaSchemas` is up to each project, but you can find an [example of implementation] in the `template-kafka-stream-msk` project with the corresponding [sbt command] defined in the `build.sbt` file

Add these lines in your `.pre-commit-config.yaml` file to enable this pre-commit hook:
```yaml
repos:
  # [...]
  - repo: https://github.com/Kpler/kp-pre-commit-hooks.git
    rev: v0.22.0
    hooks:
      # [...]
      - id: kafka-check-schemas
```

#### `terraform-repo-compliance`

Check that the Terraform repository follows Kpler's compliance rules:
- Region consistency: If any config file contains a region (e.g., `dev-main.ireland.tfvars`), then ALL main config files must specify a region. Files without region (e.g., `dev-main.tfvars`) are only allowed if NO files have regions.

This hook runs on pre-commit and checks `.tfvars` files.

Add these lines in your `.pre-commit-config.yaml` file to enable this pre-commit hook:
```yaml
repos:
  # [...]
  - repo: https://github.com/Kpler/kp-pre-commit-hooks.git
    rev: v0.22.0  # Use the latest version
    hooks:
      # [...]
      - id: terraform-repo-compliance
```

#### `gitops-values-validation`

Validates every `gitops/<application>/<service>/values-<env>-<instance>.yaml` against the JSON schema of the
`platform-managed-chart` version it uses, and keeps the `$schema` header of the values files in sync with `Chart.yaml`.

It also guards the External Secrets Operator migration to `external-secrets.io/v1` (PTFM-27123):

- **Error:** a YAML file or Helm template tracked in the repository sets `apiVersion: external-secrets.io/v1beta1`
  (or `v1alpha1`). Use `external-secrets.io/v1`; the spec fields are the same.
- **Warning, for now:** a service instance pins `platform-managed-chart` below `0.1.355`, which still renders
  ExternalSecrets as `v1beta1`. Bump to `0.1.384` or later: `0.1.355` to `0.1.383` reject full self-service secret paths. This becomes an error (`FAIL_ON_PMC_WITHOUT_EXTERNAL_SECRETS_V1`) once every
  repository is migrated.

#### `sops-shared-key-warning`

Warns, without blocking the commit, when committed SOPS files or `.sops.yaml` creation rules use a KMS key shared with other repositories.
A shared key lets everyone who can use it read every repository's secrets, so each repository (ideally each stack and environment) should use its own key.

- Reads only the SOPS metadata (the key ARNs). It never decrypts anything.
- Files whose Terraform stack configures an administrative provider (by default `okta`, `auth0`, `github`, `twingate`, `wiz`, `cloudflare`, `snowflake`, `postgresql`, `mysql`, `clickhouse`) are listed first. Override the list with repeated `--admin-provider` arguments.
- Always exits 0. It does nothing until at least one `--shared-key` (key id, key ARN or alias name) is configured. Matching is a substring of the KMS ARNs recorded in each file, so pass the key id; an alias name only matches files encrypted through the alias ARN.

```yaml
repos:
  # [...]
  - repo: https://github.com/Kpler/kp-pre-commit-hooks.git
    rev: <latest tag>  # the first release that includes this hook
    hooks:
      # [...]
      - id: sops-shared-key-warning
        args: [--shared-key, "<shared key id or ARN>"]
```

To move a file to a dedicated key: add the key to `.sops.yaml`, run `sops updatekeys <file>`, check that every reader (Atlantis, CI) can use the new key, remove the shared key the same way, run `sops rotate -i <file>` (new data key), then rotate the secret values.

[example of implementation]: https://github.com/Kpler/template-kafka-stream-msk/blob/main/src/ci/scala/schema_generator/VulcanSchemaGenerator.scala
[sbt command]: https://github.com/Kpler/template-kafka-stream-msk/blob/main/build.sbt#L75

### Contributing

#### Debugging / testing
Hooks can be tried locally using `try-repo`
For example if I want to try `check-branch-linearity` from another repo
I can do:
```bash
pre-commit try-repo path_to_this_repo/kp-pre-commit-hooks/ check-branch-linearity --hook-stage push --verbose
```


### Local Debugging of Schema Validation Logic

Prereq:
`poetry install`

An example for testing against a repo:
`poetry run python kp_pre_commit_hooks/gitops_values_validation.py ~/repos/mt-inbox-gitops`

Send the entire gitops repository path in for it to parse through the gitops repository for validation.
