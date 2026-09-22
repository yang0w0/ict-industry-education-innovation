# Repository Readiness Baseline

## Established now

- Local Git repository with `main` as the intended default branch.
- AI operating instructions, contribution rules, security guidance, change log, code ownership, Pull Request template and Issue forms.
- Documentation map, project standards, naming rules and enforced absolute-path policy.
- Ignored local configuration, secrets, generated artifacts, benchmark output and editor state.
- Pinned Python dependencies for document-generation tools.
- Go module for the gateway, Mock backend, benchmark tools and structure checker.
- Dockerfile, Compose stack, health checks, deployment documentation and reproducible validation scripts.
- Unit, contract, end-to-end, fault-injection and performance test assets.
- A GitHub Actions hygiene workflow that validates governance files, Python syntax, machine-specific paths and module-boundary structure.

## Required before first source release

1. Make an initial local commit after reviewing staged files.
2. Create the private GitHub repository and protect `main` with Pull Request review and required `Repository hygiene` checks.
3. Run the repository hygiene workflow on the protected branch and resolve any environment-specific failures.
4. Replace the provisional code owner if the GitHub account or team changes.

## Deliberate exclusions

No license has been selected because this is intended to remain a private competition project. No automatic production deployment workflow is included; deployment remains an explicit local or Compose operation. The hygiene workflow intentionally validates repository structure rather than claiming full runtime coverage of incomplete application code.
