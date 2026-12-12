# CLAUDE.md

Read `AGENTS.md` (runbook, boundaries, module map). Project state: `STATE.md`; plan: `PLAN.md`; decisions: `DECISIONS.md`.
Run `python tools/verify.py --quick` before and after changes; `python tools/verify.py` before a release.

## Agent contract (all forges)

- Every command accepts `--json` (JSON on stdout; errors are one JSON envelope on stdout, stderr stays empty, exit 2 = usage). `--version` exits 0.
- ``mrforge.cmd <cmd>`` — `capabilities` is brief by default (full dump behind its flag); `doctor` and `plan "<task>"` exist on every forge.
- MCP: opt-in MCP bridge `forge_mcp.py`: tools `plan` / `capabilities` / `doctor` / `run`, stdio, never auto-started.
- Conformance: this repo's `test_agent_contract.py` runs in its suite/CI.
