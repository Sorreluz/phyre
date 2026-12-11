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
- [ ] All showcase claims use public OSINT only (`VERIFIED`/`INFERRED`/`UNKNOWN`) and pass Stage 4 Chesterton's Fence audit
