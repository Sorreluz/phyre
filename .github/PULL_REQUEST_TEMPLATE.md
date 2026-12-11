## Summary
<!-- What does this PR add or improve? -->

## Type of Change
- [ ] New Product Category Showcase (`examples/`)
- [ ] New OSINT Connector / Analyzer
- [ ] Hardware-as-Code / Web UI / MCP improvement
- [ ] Bug fix / Docs / Tests

## Verification Checklist
- [ ] Core `src/phyre/` remains zero-dependency (Python 3.10+ stdlib)
- [ ] `PYTHONPATH=src python3 -m unittest discover -s tests -v` passes
- [ ] `PYTHONPATH=src python3 -m phyre check .` passes (no forbidden binary/PDF/CAD files; all `VERIFIED` claims cite public sources; FTO & Red-Team gates pass)
- [ ] Commits are signed off with `git commit -s` (DCO origin certification)
