# Development workspace alignment implementation plan

> For agentic workers: execute inline with superpowers:executing-plans. The user authorized updating this workspace and preserving history on zay.

**Goal:** Make this repository a complete development workspace based on the merged delivery source.

**Architecture:** Replace matching engineering files with the merged baseline. Retain and register useful original-only assets. Store delivery payloads outside the development repository and synchronize portable references and governance.

**Tech Stack:** Go 1.27, PowerShell 7, Python, Git.

**Spec:** [Approved scope](workspace-alignment-2026-10-28.md).

## Global constraints

- Preserve Go module and public protocol contracts.
- L3 is required; normal configurations enable enforce; only named L1/L2 baselines disable it.
- No committed binary, model, raw output, credential or machine-specific path.
- Preserve historical zay commit and original-only assets.

## Review focus

- A retained script must resolve its renamed configuration from any working directory.
- Governance documents and structure checker must cover CI and Copilot consistently.
- Delivery-specific links must not become broken repository links.
- Generated plans must match their generator and tracked source hashes.
- Native dependencies and model weights remain external to the development repository.

## Tasks

- [x] Preserve original tracked changes on remote zay and create a separate local branch.
- [x] Save a local original-file snapshot and Git bundle before replacement.
- [x] Import merged engineering files and preserve useful original-only files.
- [x] Organize legacy documents, named baselines and launchers; update references.
- [x] Restore governance coverage and test the Copilot structure gate before changing it.
- [x] Regenerate document synchronization and source inventory.
- [x] Run proportional verification and inspect final differences.

## Execution ledger

- Remote zay verified at `9193929abc88393d74b16dc3bd0415f38ba9ef01` before engineering replacement.
- Ruling: preserve locally ignored artifacts and editor memories; do not put them in the source export or remote snapshot.
- Ruling: existing merged implementation is imported as an already validated baseline; no gateway feature is being redesigned in this task.

- Ruling: preserve the original required-L3 generator/verifier/alignment policy where the delivery snapshot retained obsolete optional wording. Regenerate rather than hand-edit Word.
- Review: repaired the full L1/L2/L3 profile mistaken for an ablation; restored exported config and governance dependencies; preserved GitHub workflow YAML event keys; separated management credentials in the visual harness.
- Verification: build, all Go tests and vet pass; 47 live-demo Python tests, browser tests, visual-validity tests and all PowerShell parses pass; isolated Mock visual acceptance passes 50/50. Final export and inventory checks are recorded in the result document.
- Ruling: the active workspace prevents physical directory rename. A canonical maas-smart-gateway directory junction points at the same working tree, preserving the current session without copying source.
