# Zenodo Archival DOI Guide (Post-Release Only)

Do **not** pre-mint a Zenodo DOI for pre-release commits (`v1.0.0-rc1`). Mint a persistent DOI strictly upon tagging the final `v1.0.0` release after manuscript & institutional release clearance:

1. Authorize Zenodo GitHub integration for `YUNGU23/ASTG-CodeBench`.
2. Verify `pytest -v` passes 100%, `data/v1.0/manifest.sha256` matches all `N=140` blind cases, and `paper_assets/` reflects the final verified tables and Figure 2.
3. Publish GitHub Release `v1.0.0` and record the minted Zenodo DOI in `README.md` and `CITATION.cff`.
