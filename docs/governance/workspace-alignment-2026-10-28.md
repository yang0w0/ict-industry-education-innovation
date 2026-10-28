# Development workspace alignment

Date: 2026-10-28. Status: approved by the project owner in this session.

Use the merged 20261028 delivery source as the authoritative engineering baseline. On conflicts, select the merged source. Retain useful original-only configurations, deployment assets, validation scripts, experiment records and development tools. Keep the existing Go module `maas-smart-gateway`, module boundaries and public contracts.

The development repository keeps cmd, internal, services, config, deploy, tests, tools, docs, assets and data at its root. Delivery reports, model weights, native libraries and large experiment outputs remain in the separate delivery workspace. Preserve local ignored artifacts and editor memory; do not publish binaries or private local state.

ECHO-32 is required for final delivery. Normal configuration enables L3 in enforce mode. Configurations that disable L3 must explicitly identify themselves as L1/L2 baselines. Preserve independent safety, precision, false-hit, query P95 and cold-state benefit acceptance gates.

Preserve the stronger original governance coverage for CI ownership and Copilot instructions. Keep restored tools and host monitoring documentation consistent with their actual configuration names and ports. Archive historical report text without changing measured results.

Before replacement, save the original state on remote zay. That snapshot is commit `9193929abc88393d74b16dc3bd0415f38ba9ef01`. New work uses a separate local branch; the historical zay snapshot is not overwritten with the aligned tree.

Validate build, Go tests and vet, structure checker and its tests, document synchronization, all configurations, restored script parsing and a controlled Mock smoke. Record any unavailable or unexecuted checks explicitly.
