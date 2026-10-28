# Development repository structure

This repository is the development source for RouteCache Gateway. The Go module remains maas-smart-gateway. Competition submission bundles, models, native dependencies and large experiment outputs are maintained separately.

| Path | Responsibility |
| --- | --- |
| cmd/ | M12 process assembly |
| internal/ | M0-M11 production modules and their unit tests |
| services/ | M13 Mock backend |
| config/ | M0 normal profiles and explicitly named L1/L2 ablations |
| deploy/ | M15 deployment and monitoring |
| tests/ and .github/workflows/ | M16 HTTP regression, recording tools and CI |
| tools/ | M14 load generation, live demo, diagnostics, documents and structure gate |
| docs/ | Contracts, governance, architecture, operations, experiments, deliverables and history |
| assets/ and data/ | Small distributable figures and test datasets |
| bin/, tmp/, artifacts/ | Ignored local generated output |

Start with [AGENTS](../AGENTS.md), [module map](INTERFACES.md) and [documentation map](README.md). Put historical standalone reports in docs/archive/, current experiment summaries in docs/experiments/, and architecture decisions in docs/architecture/. Do not add competing root documentation directories.

New paths use lowercase ASCII kebab-case or language/community conventions. Original report names may remain unchanged when already referenced. Imported legacy final documents have an explicit path mapping in governance/workspace-alignment-map-2026-10-28.json.

The single source of project rules is AGENTS.md. Editor instructions are thin pointers to it. CODEOWNERS, CONTRIBUTING.md, SECURITY.md, CODE_OF_CONDUCT.md, .editorconfig and CI provide complementary enforcement.
