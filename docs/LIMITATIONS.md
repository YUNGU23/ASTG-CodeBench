# Limitations & Precheck Scope Boundaries

1. **Controlled synthetic 2D layouts**: All `N=140` test cases are parametrically generated 2D multifamily floor plans designed for controlled near-threshold stress testing ($\theta \pm \delta$), not permitted real-building CAD drawings or 3D IFC/BIM models.
2. **Three pure-2D rule families**: Coverage is intentionally bounded to 3 geometric/topological rule families (`IBC_1020.3`, `IBC_1006.2.1`/`§1020.5`, `A117_DOOR_MANEUVERING`) that can be rigorously verified in 2D floor plans without unmodeled elevation/schedule inputs.
3. **Model-code precheck only**: Thresholds reflect baseline U.S. model codes (IBC 2024, ICC A117.1-2017, 2010 ADA) and do not encode local state/municipal amendments.
4. **No automated layout repair or statutory sign-off**: The verifier produces deterministic clause-level counterexample witnesses (`PASS | FAIL | INDETERMINATE`) for assistive human-in-the-loop prechecks; final statutory review remains solely with U.S.-licensed design professionals and the Authority Having Jurisdiction (AHJ).
