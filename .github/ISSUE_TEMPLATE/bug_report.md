---
name: Bug Report
about: Report an incorrect ground-truth record, geometric operator edge case, or K3 verifier bug
title: '[BUG]: '
labels: 'bug'
assignees: ''
---

### Affected Case ID / Rule Family
- **Case ID**: (e.g. `case_<32hex>`)
- **Rule Family**: (`IBC_1020.3`, `IBC_1006.2.1`, or `A117_DOOR_MANEUVERING`)

### Expected vs. Actual Result
- **Expected Verdict**: (`PASS`, `FAIL`, or `INDETERMINATE`)
- **Actual Verifier Verdict**: (`PASS`, `FAIL`, or `INDETERMINATE`)

### Steps to Reproduce
```bash
astg-bench audit data/v1.0/cases/<case_id>.json
```

### Environment
- OS: (Windows / Linux / macOS)
- Python Version:
- ASTG-CodeBench Version: (e.g. `1.0.0-rc1`)
