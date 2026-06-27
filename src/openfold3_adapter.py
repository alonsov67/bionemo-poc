from __future__ import annotations

import datetime as dt
import json
import math
import os
import re
import time
from pathlib import Path
from typing import Any

import requests

from dock_visual_pipeline import (
    collect_checksums,
    infer_bonds,
    parse_pdb,
    render_html,
    render_svg,
    slugify,
    write_json,
)


API_URL = "https://health.api.nvidia.com/v1/biology/openfold/openfold3/predict"
ARTIFACT_ROOT = Path("artifacts/openfold3")
PROTEIN_ALPHABET = set("ACDEFGHIKLMNPQRSTVWY")


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def timestamp_id() -> str:
    return utc_now().strftime("%Y%m%dT%H%M%SZ")


def validate_protein_sequence(sequence: str) -> str:
    normalized = re.sub(r"\s+", "", sequence).upper()
    if len(normalized) < 2:
        raise ValueError("Protein sequence must contain at least 2 residues.")
    if len(normalized) > 4096:
        raise ValueError("Protein sequence must contain at most 4096 residues.")
    invalid = sorted(set(normalized) - PROTEIN_ALPHABET)
    if invalid:
        raise ValueError(f"Invalid protein residues: {', '.join(invalid)}")
    return normalized


def build_payload(
    sequence: str,
    ligand_kind: str,
    ligand_value: str,
    diffusion_samples: int,
    output_format: str,
) -> dict[str, Any]:
    seq = validate_protein_sequence(sequence)
    if diffusion_samples < 1 or diffusion_samples > 5:
        raise ValueError("diffusion_samples must be between 1 and 5.")
    if output_format not in {"pdb", "cif"}:
        raise ValueError("output_format must be pdb or cif.")

    molecules: list[dict[str, Any]] = [
        {
            "type": "protein",
            "id": "A",
            "sequence": seq,
            "diffusion_samples": diffusion_samples,
            "msa": {
                "main": {
                    "a3m": {
                        "alignment": f">query\n{seq}",
                        "format": "a3m",
                    }
                }
            },
        }
    ]

    clean_ligand = ligand_value.strip()
    if clean_ligand:
        if ligand_kind == "CCD code":
            molecules.append(
                {
                    "type": "ligand",
                    "id": "L",
                    "ccd_codes": clean_ligand.upper(),
                }
            )
        elif ligand_kind == "SMILES":
            molecules.append(
                {
                    "type": "ligand",
                    "id": "L",
                    "smiles": clean_ligand,
                }
            )
        else:
            raise ValueError("ligand_kind must be CCD code or SMILES.")

    request_id = f"openfold3_{timestamp_id()}"
    return {
        "request_id": request_id,
        "inputs": [
            {
                "input_id": "prediction_1",
                "output_format": output_format,
                "molecules": molecules,
            }
        ],
    }


def experiment_dir_for(payload: dict[str, Any], label: str) -> Path:
    request_id = str(payload.get("request_id") or timestamp_id())
    return ARTIFACT_ROOT / f"{slugify(label)}-{slugify(request_id)}"


def save_structures(
    result: dict[str, Any],
    experiment_dir: Path,
) -> list[dict[str, Any]]:
    structures_dir = experiment_dir / "structures"
    structures_dir.mkdir(parents=True, exist_ok=True)
    metrics: list[dict[str, Any]] = []

    outputs = result.get("outputs")
    if not isinstance(outputs, list) or not outputs:
        raise ValueError("Response JSON does not contain outputs.")

    first_output = outputs[0]
    samples = first_output.get("structures_with_scores")
    if not isinstance(samples, list) or not samples:
        raise ValueError("Response JSON does not contain structures_with_scores.")

    for index, sample in enumerate(samples, start=1):
        structure = sample.get("structure")
        file_format = sample.get("format")
        if not structure or file_format not in {"pdb", "cif"}:
            raise ValueError(f"Structure sample {index} is missing structure/format.")
        structure_path = structures_dir / f"openfold3_structure_{index}.{file_format}"
        structure_path.write_text(structure, encoding="utf-8")
        metrics.append(
            {
                "index": index,
                "format": file_format,
                "path": str(structure_path),
                "confidence_score": sample.get("confidence_score"),
                "complex_plddt_score": sample.get("complex_plddt_score"),
                "complex_pde_score": sample.get("complex_pde_score"),
                "ptm_score": sample.get("ptm_score"),
                "iptm_score": sample.get("iptm_score"),
            }
        )

    write_json(experiment_dir / "metrics.json", metrics)
    return metrics


def finite_scores(metrics: list[dict[str, Any]]) -> list[dict[str, Any]]:
    checked: list[dict[str, Any]] = []
    for row in metrics:
        score_state = {}
        for key, value in row.items():
            if key.endswith("_score") and value is not None:
                score_state[key] = isinstance(value, int | float) and math.isfinite(value)
        checked.append({"index": row.get("index"), "score_fields_finite": score_state})
    return checked


def render_first_pdb(metrics: list[dict[str, Any]], experiment_dir: Path) -> dict[str, str] | None:
    first_pdb = next((row for row in metrics if row.get("format") == "pdb"), None)
    if not first_pdb:
        return None

    pdb_path = Path(str(first_pdb["path"]))
    protein_atoms, hetero_atoms, conect = parse_pdb(pdb_path)
    ligand_serials = {atom.serial for atom in hetero_atoms}
    ligand_bonds = [
        pair for pair in conect if pair[0] in ligand_serials and pair[1] in ligand_serials
    ]
    if hetero_atoms and not ligand_bonds:
        ligand_bonds = infer_bonds(hetero_atoms)

    views_dir = experiment_dir / "views"
    views_dir.mkdir(parents=True, exist_ok=True)
    title = "OpenFold3 prediction"
    subtitle = f"Structure sample {first_pdb['index']}"
    svg_path = views_dir / "openfold3_structure_1.svg"
    html_path = views_dir / "openfold3_structure_1.html"
    render_svg(svg_path, title, subtitle, protein_atoms, hetero_atoms, ligand_bonds)
    render_html(html_path, title, subtitle, protein_atoms, hetero_atoms, ligand_bonds)
    return {"svg": str(svg_path), "html": str(html_path)}


def run_hosted_prediction(
    payload: dict[str, Any],
    label: str,
    timeout_seconds: int = 300,
) -> tuple[Path, dict[str, Any]]:
    api_key = os.getenv("NGC_API_KEY")
    if not api_key:
        raise ValueError("NGC_API_KEY is not available in the process environment.")

    experiment_dir = experiment_dir_for(payload, label)
    if experiment_dir.exists():
        raise FileExistsError(f"Experiment directory already exists: {experiment_dir}")
    experiment_dir.mkdir(parents=True)

    started_at = utc_now()
    execution: dict[str, Any] = {
        "experiment_id": experiment_dir.name,
        "started_at": started_at.isoformat(),
        "mode": "hosted_nvidia_api",
        "endpoint": API_URL,
        "timeout_seconds": timeout_seconds,
        "status": "running",
    }
    write_json(experiment_dir / "request_payload.json", payload)

    response: requests.Response | None = None
    started = time.monotonic()
    try:
        response = requests.post(
            API_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=timeout_seconds,
        )
        execution["http_status"] = response.status_code
        execution["request_duration_seconds"] = round(time.monotonic() - started, 3)
        response.raise_for_status()
        result = response.json()
        write_json(experiment_dir / "response.json", result)
        metrics = save_structures(result, experiment_dir)
        execution["metrics"] = metrics
        execution["validation"] = {
            "valid_json": True,
            "structure_count": len(metrics),
            "score_checks": finite_scores(metrics),
        }
        rendered = render_first_pdb(metrics, experiment_dir)
        if rendered:
            execution["visualization"] = rendered
        execution["status"] = "succeeded"
    except requests.Timeout:
        execution["status"] = "failed"
        execution["error"] = {
            "type": "Timeout",
            "message": f"Request exceeded {timeout_seconds} seconds.",
        }
        raise
    except requests.RequestException as exc:
        execution["status"] = "failed"
        execution["error"] = {"type": type(exc).__name__, "message": str(exc)}
        if response is not None:
            execution["http_status"] = response.status_code
            (experiment_dir / "error-response.txt").write_text(
                response.text,
                encoding="utf-8",
            )
        raise
    except ValueError as exc:
        execution["status"] = "failed"
        execution["error"] = {"type": type(exc).__name__, "message": str(exc)}
        if response is not None:
            (experiment_dir / "invalid-json-or-schema.txt").write_text(
                response.text,
                encoding="utf-8",
            )
        raise
    finally:
        finished_at = utc_now()
        execution["finished_at"] = finished_at.isoformat()
        execution["duration_seconds"] = round(
            (finished_at - started_at).total_seconds(),
            3,
        )
        write_json(experiment_dir / "execution_metadata.json", execution)
        write_json(experiment_dir / "checksums.json", collect_checksums(experiment_dir))

    return experiment_dir, execution
