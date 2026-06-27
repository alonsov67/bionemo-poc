# Docking and visualization pipeline

This pipeline is a reproducible scaffold for public protein-ligand cases such
as aspirin with COX-2/PTGS2. It separates four concerns:

1. Fetch public structural inputs.
2. Preserve raw inputs and run metadata.
3. Visualize a ligand pose against a protein structure.
4. Leave docking/model generation as explicit adapter stages.

It does not make clinical, therapeutic, safety, or efficacy claims.

## Current CLI

Run from the repository root:

```bash
conda run -n salud_ai python src/dock_visual_pipeline.py \
  --case configs/aspirin_cox2_case.json \
  --fetch \
  --visualize
```

`--fetch` downloads public inputs declared in the case file. Because this is a
network action, request approval before using it.

`--visualize` renders:

- `views/pose.svg`: static view similar to the reference image.
- `views/pose.html`: interactive no-dependency browser view.

Each run writes a unique directory under:

```text
artifacts/docking/
```

The directory contains:

- `request_metadata.json`
- `execution_metadata.json`
- `checksums.json`
- `raw/` downloaded inputs, when `--fetch` is used
- `views/` visual outputs, when `--visualize` is used

Existing experiment directories are never overwritten.

## How pose selection works

The visualizer first looks for the configured ligand `component_id` among
`HETATM` records in the protein PDB. If found, that is treated as the pose.

If no ligand pose is present in the PDB, it can render a fetched SDF molecule
near the protein centroid. That mode is clearly labeled
`external_sdf_not_docked` and must not be interpreted as docking.

## Adapter roadmap

The same experiment directory layout can accept additional stages:

- `Boltz2`: predict a protein or complex structure, then save raw response,
  model metadata, confidence metrics, and structures.
- `RFDiffusion`: design de novo binder candidates, preserving sequence,
  backbone, model parameters, and confidence/quality filters.
- `GenMol`: generate aspirin-like molecules, preserving prompts or constraints,
  SMILES/SDF outputs, filters, and provenance.
- `DiffDock` or `Vina`: generate protein-ligand poses and scores, then feed the
  selected pose into this visualizer.
- Experimental validation planning: use model outputs only as hypotheses for
  crystallography or orthogonal assays, with controls and human scientific
  review.

Only use hosted endpoints or transmit new biological or chemical inputs after
explicit approval and a privacy/security check.
