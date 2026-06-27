from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import streamlit as st
import streamlit.components.v1 as components

from dock_visual_pipeline import (
    build_experiment_dir,
    collect_checksums,
    ensure_new_dir,
    fetch_inputs,
    source_urls,
    timestamp_id,
    validate_config,
    visualize,
    write_json,
)
from openfold3_adapter import build_payload, run_hosted_prediction


ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = ROOT / "configs"
GENERATED_CONFIG_DIR = CONFIG_DIR / "generated"
ARTIFACT_DIR = ROOT / "artifacts" / "docking"


@dataclass(frozen=True)
class Preset:
    label: str
    path: Path


PRESETS = [
    Preset("Aspirin + COX-2", CONFIG_DIR / "aspirin_cox2_case.json"),
    Preset("Ibuprofen + COX-2", CONFIG_DIR / "ibuprofen_cox2_case.json"),
]


def user_safe_path(path: Path | str) -> str:
    text = str(path)
    home = str(Path.home())
    if text == home:
        return "$HOME"
    if text.startswith(home + os.sep):
        return "$HOME" + text[len(home) :]
    return text


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def save_generated_config(config: dict[str, Any]) -> Path:
    GENERATED_CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    case_id = config.get("case_id", "custom-case")
    path = GENERATED_CONFIG_DIR / f"{case_id}-{timestamp_id()}.json"
    write_json(path, config)
    return path


def run_visual_case(
    config: dict[str, Any],
    config_path: Path,
    fetch_requested: bool,
) -> tuple[Path, dict[str, Any]]:
    validate_config(config, fetch_requested=fetch_requested)
    experiment_dir = build_experiment_dir(
        str(config.get("case_id") or config_path.stem),
        explicit_id=None,
    )
    ensure_new_dir(experiment_dir)

    execution: dict[str, Any] = {
        "experiment_id": experiment_dir.name,
        "case_config": str(config_path),
        "fetch_requested": fetch_requested,
        "visualize_requested": True,
        "external_sources": source_urls(config),
        "launched_from": "streamlit_workbench",
        "no_secrets_expected": True,
    }
    write_json(experiment_dir / "request_metadata.json", config)

    try:
        if fetch_requested:
            execution["fetch"] = fetch_inputs(config, experiment_dir)
        execution["visualization"] = visualize(config, experiment_dir)
        execution["status"] = "succeeded"
    except Exception as exc:
        execution["status"] = "failed"
        execution["error"] = {
            "type": type(exc).__name__,
            "message": str(exc),
        }
        raise
    finally:
        write_json(experiment_dir / "execution_metadata.json", execution)
        write_json(experiment_dir / "checksums.json", collect_checksums(experiment_dir))

    return experiment_dir, execution


def list_experiments() -> list[Path]:
    if not ARTIFACT_DIR.exists():
        return []
    return sorted(
        [path for path in ARTIFACT_DIR.iterdir() if path.is_dir()],
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )


def read_optional_json(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        return load_json(path)
    except json.JSONDecodeError:
        return None


def display_experiment(experiment_dir: Path) -> None:
    summary = read_optional_json(experiment_dir / "visualization_summary.json")
    execution = read_optional_json(experiment_dir / "execution_metadata.json")
    svg_path = experiment_dir / "views" / "pose.svg"
    html_path = experiment_dir / "views" / "pose.html"

    st.subheader(experiment_dir.name)
    if execution:
        status = execution.get("status", "unknown")
        st.metric("Status", status)
        if execution.get("error"):
            st.error(
                f"{execution['error'].get('type')}: "
                f"{execution['error'].get('message')}"
            )

    if summary:
        c1, c2, c3 = st.columns(3)
        c1.metric("Protein points", summary.get("protein_residue_points", 0))
        c2.metric("Ligand atoms", summary.get("ligand_atoms", 0))
        c3.metric("Pose source", summary.get("pose_source", "unknown"))

    if html_path.exists():
        st.caption("Interactive view")
        components.html(html_path.read_text(encoding="utf-8"), height=780, scrolling=False)
    elif svg_path.exists():
        st.caption("Static SVG view")
        st.image(str(svg_path))
    else:
        st.info("No visualization output found for this experiment.")

    with st.expander("Execution metadata"):
        st.json(execution or {})
    with st.expander("Visualization summary"):
        st.json(summary or {})


def preset_config(label: str) -> dict[str, Any]:
    for preset in PRESETS:
        if preset.label == label:
            return load_json(preset.path)
    return load_json(PRESETS[0].path)


def build_custom_config() -> dict[str, Any]:
    st.write("Create a public protein-ligand case without editing JSON by hand.")
    c1, c2 = st.columns(2)
    protein_name = c1.text_input("Protein name", "COX-2 / PTGS2")
    pdb_id = c2.text_input("RCSB PDB ID", "5F19").strip().upper()

    c3, c4, c5 = st.columns(3)
    ligand_name = c3.text_input("Ligand name", "ibuprofen").strip().lower()
    component_id = c4.text_input("RCSB component ID", "IBP").strip().upper()
    pubchem_cid = c5.text_input("PubChem CID", "3672").strip()

    safe_ligand = ligand_name.replace(" ", "-") or "ligand"
    safe_protein = protein_name.split("/")[0].strip().lower().replace(" ", "-")
    return {
        "case_id": f"{safe_ligand}-{safe_protein}",
        "title": f"{ligand_name.title()} docking to {protein_name}",
        "description": "Public workbench case generated from the Streamlit UI.",
        "protein": {
            "name": protein_name,
            "source": "rcsb_pdb",
            "pdb_id": pdb_id,
        },
        "ligand": {
            "name": ligand_name,
            "component_id": component_id,
            "pubchem_cid": int(pubchem_cid) if pubchem_cid.isdigit() else pubchem_cid,
        },
        "docking": {
            "engine": "pending",
            "score": None,
            "confidence": None,
            "notes": "Visualization case generated by the local workbench. Add a docking adapter before treating it as a docked pose.",
        },
        "scientific_limits": [
            "This case is for technical workflow validation only.",
            "A predicted pose or favorable score does not prove binding affinity, efficacy, toxicity, safety, or clinical utility.",
        ],
    }


def docking_tab() -> None:
    st.header("Protein-ligand visualization")
    st.caption("Fetch public RCSB/PubChem inputs, preserve metadata, and view the pose.")

    mode = st.radio(
        "Case source",
        ["Preset", "Custom"],
        index=0,
        horizontal=True,
    )
    if mode == "Preset":
        label = st.selectbox("Preset", [preset.label for preset in PRESETS])
        config = preset_config(label)
        config_path: Path | None = next(
            preset.path for preset in PRESETS if preset.label == label
        )
    else:
        config = build_custom_config()
        config_path = None

    with st.expander("Case configuration", expanded=False):
        st.json(config)

    urls = source_urls(config)
    with st.expander("External sources", expanded=True):
        if urls:
            for key, value in urls.items():
                st.code(f"{key}: {value}", language="text")
        else:
            st.warning("No downloadable public sources are configured.")

    approve_fetch = st.checkbox(
        "I approve downloading public structural data from RCSB/PubChem for this run.",
        value=False,
    )
    run_button = st.button("Fetch and visualize", type="primary", disabled=not approve_fetch)

    if run_button:
        with st.status("Running visual pipeline...", expanded=True) as status:
            st.write("Validating case configuration")
            try:
                validate_config(config, fetch_requested=True)
                st.write("Creating non-destructive experiment directory")
                st.write("Downloading public inputs")
                st.write("Rendering SVG and HTML views")
                saved_config_path = config_path or save_generated_config(config)
                experiment_dir, execution = run_visual_case(
                    config,
                    config_path=saved_config_path,
                    fetch_requested=True,
                )
            except Exception as exc:
                status.update(label="Pipeline failed", state="error")
                st.error(f"{type(exc).__name__}: {exc}")
            else:
                status.update(label="Pipeline completed", state="complete")
                st.success(f"Experiment created: {experiment_dir}")
                display_experiment(experiment_dir)

    st.divider()
    experiments = list_experiments()
    if experiments:
        selected = st.selectbox(
            "Open previous experiment",
            experiments,
            format_func=lambda path: path.name,
        )
        display_experiment(selected)
    else:
        st.info("No docking experiments yet.")


def openfold3_tab() -> None:
    st.header("OpenFold3 adapter")
    st.caption("Use the installed BioNeMo OpenFold3 skill pattern with explicit approval.")

    key_available = bool(os.getenv("NGC_API_KEY"))
    st.metric("NGC_API_KEY", "available" if key_available else "missing")
    st.write("Create a hosted OpenFold3 prediction request and save it in a unique experiment directory.")

    c1, c2, c3 = st.columns(3)
    output_format = c1.selectbox("Output format", ["pdb", "cif"], index=0)
    diffusion_samples = c2.number_input("Diffusion samples", min_value=1, max_value=5, value=1, step=1)
    label = c3.text_input("Experiment label", "openfold3-protein-ligand")

    sequence = st.text_area(
        "Protein sequence",
        value="MKTVRQERLKSIVR",
        height=110,
    )
    ligand_kind = st.radio("Ligand input", ["None", "CCD code", "SMILES"], horizontal=True)
    ligand_value = ""
    if ligand_kind == "CCD code":
        ligand_value = st.text_input("Ligand CCD code", "AIN")
    elif ligand_kind == "SMILES":
        ligand_value = st.text_input("Ligand SMILES", "CC(=O)OC1=CC=CC=C1C(=O)O")

    effective_ligand_kind = "CCD code" if ligand_kind == "None" else ligand_kind
    effective_ligand_value = "" if ligand_kind == "None" else ligand_value
    try:
        payload = build_payload(
            sequence=sequence,
            ligand_kind=effective_ligand_kind,
            ligand_value=effective_ligand_value,
            diffusion_samples=int(diffusion_samples),
            output_format=output_format,
        )
    except ValueError as exc:
        payload = None
        st.error(str(exc))
    else:
        with st.expander("OpenFold3 request payload", expanded=False):
            st.json(payload)

    approve_nvidia = st.checkbox(
        "I approve transmitting this sequence/ligand to the hosted NVIDIA OpenFold3 endpoint.",
        value=False,
    )
    can_run = approve_nvidia and key_available and payload is not None
    if st.button("Run hosted OpenFold3 prediction", disabled=not can_run, type="primary"):
        with st.status("Running hosted OpenFold3 prediction...", expanded=True) as status:
            st.write("Saving request payload")
            st.write("Calling hosted NVIDIA endpoint")
            st.write("Preserving raw response and structures")
            try:
                experiment_dir, execution = run_hosted_prediction(payload, label=label)
            except Exception as exc:
                status.update(label="OpenFold3 prediction failed", state="error")
                st.error(f"{type(exc).__name__}: {exc}")
            else:
                status.update(label="OpenFold3 prediction completed", state="complete")
                st.success(f"Experiment created: {experiment_dir}")
                st.json(execution.get("metrics", []))
                visualization = execution.get("visualization")
                if visualization and Path(visualization["html"]).exists():
                    components.html(
                        Path(visualization["html"]).read_text(encoding="utf-8"),
                        height=780,
                        scrolling=False,
                    )

    st.subheader("Planned model adapters")
    st.table(
        [
            {
                "adapter": "OpenFold3",
                "status": "installed skill",
                "role": "Protein, ligand, DNA/RNA, or complex prediction",
            },
            {
                "adapter": "Boltz2",
                "status": "planned",
                "role": "Protein or complex structure prediction",
            },
            {
                "adapter": "RFDiffusion",
                "status": "planned",
                "role": "De novo binder design",
            },
            {
                "adapter": "GenMol",
                "status": "planned",
                "role": "Generate aspirin/ibuprofen-like molecules",
            },
            {
                "adapter": "DiffDock/Vina",
                "status": "planned",
                "role": "Docking pose generation and scoring",
            },
        ]
    )


def main() -> None:
    st.set_page_config(
        page_title="BioNeMo PoC Workbench",
        page_icon="B",
        layout="wide",
    )
    st.title("BioNeMo PoC Workbench")
    st.caption("Research workflow UI for public protein-ligand cases and BioNeMo adapters.")

    with st.sidebar:
        st.subheader("Runtime")
        st.code(user_safe_path(ROOT), language="text")
        st.write(f"Python: `{user_safe_path(sys.executable)}`")
        st.write(f"NGC_API_KEY: `{'available' if os.getenv('NGC_API_KEY') else 'missing'}`")
        st.write("No `.env` contents are read by this app.")

    tabs = st.tabs(["Docking", "BioNeMo Skills"])
    with tabs[0]:
        docking_tab()
    with tabs[1]:
        openfold3_tab()

    st.divider()
    st.caption(
        "Research use only. Computational outputs are hypotheses and are not "
        "diagnostic, therapeutic, clinically validated, or experimental proof."
    )


if __name__ == "__main__":
    main()
