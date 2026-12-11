## Summary
<!-- Describe what this PR adds or improves -->

## Type of Change
- [ ] Public OSINT Connector (`osint.py`)
- [ ] Engineering Analyzer (`analysis.py`)
- [ ] Exporter / UI / MCP (`generators.py`, `web_ui.py`, `mcp_server.py`)
- [ ] Bug fix / Docs / Tests

## Verification Checklist
- [ ] Core `src/phyre/` remains zero-dependency (Python 3.10+ stdlib)
- [ ] `PYTHONPATH=src python3 -m unittest discover -s tests -v` passes with synthetic, brand-free tests
- [ ] `PYTHONPATH=src python3 -m phyre check . --strict` passes (no forbidden binaries/PDFs/CAD files)
- [ ] Commits are signed off with `git commit -s` (DCO origin certification)
