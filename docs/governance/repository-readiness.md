# Repository Readiness Baseline

## Established now

- Local Git repository with `main` as the intended default branch.
- AI operating instructions, contribution rules, security guidance, change log, code ownership, Pull Request template and Issue forms.
- Documentation map, project standards, naming rules and enforced absolute-path policy.
- Ignored local configuration, secrets, generated artifacts, benchmark output and editor state.
- Pinned Python dependencies for document-generation tools.
- A GitHub Actions hygiene workflow that validates required governance files and Python syntax after the remote repository is created.

## Required before first source release

1. Make an initial local commit after reviewing staged files.
2. Create the private GitHub repository and protect `main` with Pull Request review and required `Repository hygiene` checks.
3. Add language manifests for the gateway and every independent service, with fixed dependency versions and lock files.
4. Add Dockerfiles, a Compose definition, health checks, a Mock backend, test suites, deployment documentation and reproducible benchmark scripts.
5. Replace the provisional code owner if the GitHub account or team changes.

## Deliberate exclusions

No license has been selected because this is intended to remain a private competition project. No deployment workflow is included because no deployable service exists yet. No build or test workflow claims to validate unimplemented gateway code.
