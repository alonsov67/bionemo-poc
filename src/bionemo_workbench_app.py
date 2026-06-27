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
    Preset("Aspirina + COX-2", CONFIG_DIR / "aspirin_cox2_case.json"),
    Preset("Ibuprofeno + COX-2", CONFIG_DIR / "ibuprofen_cox2_case.json"),
    Preset(
        "Estradiol + receptor estrogenico alfa",
        CONFIG_DIR / "estradiol_estrogen_receptor_case.json",
    ),
    Preset(
        "Dexametasona + receptor glucocorticoide",
        CONFIG_DIR / "dexamethasone_glucocorticoid_receptor_case.json",
    ),
    Preset(
        "Cafeina + receptor de adenosina A2A",
        CONFIG_DIR / "caffeine_adenosine_a2a_receptor_case.json",
    ),
    Preset(
        "Ligando relacionado con metilfenidato + transportador de dopamina",
        CONFIG_DIR / "methylphenidate_dopamine_transporter_case.json",
    ),
    Preset(
        "Cocaina + transportador de dopamina",
        CONFIG_DIR / "cocaine_dopamine_transporter_case.json",
    ),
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


def translate_status(status: str) -> str:
    return {
        "succeeded": "completado",
        "failed": "fallido",
        "running": "en ejecucion",
        "unknown": "desconocido",
    }.get(status, status)


def translate_pose_source(source: str) -> str:
    return {
        "protein_hetatm_pose": "pose incluida en el PDB",
        "external_sdf_not_docked": "SDF externo, no dockeado",
        "missing_ligand_pose": "pose de ligando ausente",
        "unknown": "desconocida",
    }.get(source, source)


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
        st.metric("Estado", translate_status(str(status)))
        if execution.get("error"):
            st.error(
                f"{execution['error'].get('type')}: "
                f"{execution['error'].get('message')}"
            )

    if summary:
        c1, c2, c3 = st.columns(3)
        c1.metric("Puntos de proteina", summary.get("protein_residue_points", 0))
        c2.metric("Atomos del ligando", summary.get("ligand_atoms", 0))
        c3.metric(
            "Fuente de pose",
            translate_pose_source(str(summary.get("pose_source", "unknown"))),
        )

    if html_path.exists():
        st.caption("Vista interactiva")
        components.html(html_path.read_text(encoding="utf-8"), height=780, scrolling=False)
    elif svg_path.exists():
        st.caption("Vista SVG estatica")
        st.image(str(svg_path))
    else:
        st.info("No se encontro una visualizacion para este experimento.")

    with st.expander("Metadatos de ejecucion"):
        st.json(execution or {})
    with st.expander("Resumen de visualizacion"):
        st.json(summary or {})


def preset_config(label: str) -> dict[str, Any]:
    for preset in PRESETS:
        if preset.label == label:
            return load_json(preset.path)
    return load_json(PRESETS[0].path)


def build_custom_config() -> dict[str, Any]:
    st.write("Crea un caso publico proteina-ligando sin editar JSON a mano.")
    c1, c2 = st.columns(2)
    protein_name = c1.text_input("Nombre de la proteina", "COX-2 / PTGS2")
    pdb_id = c2.text_input("RCSB PDB ID", "5F19").strip().upper()

    c3, c4, c5 = st.columns(3)
    ligand_name = c3.text_input("Nombre del ligando", "ibuprofen").strip().lower()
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
    st.header("Visualizacion proteina-ligando")
    st.caption("Descarga entradas publicas RCSB/PubChem, conserva metadatos y visualiza la pose.")

    with st.expander("Como se registran y descargan los presets", expanded=False):
        st.write(
            "Cada preset es un archivo JSON dentro de `configs/`. Un preset "
            "declara un PDB ID publico de RCSB para la proteina/receptor y un "
            "component ID del ligando y/o un PubChem CID. La app no descarga "
            "nada hasta que apruebes la ejecucion con la casilla de abajo."
        )
        st.code(
            "\n".join(
                [
                    "configs/aspirin_cox2_case.json",
                    "configs/estradiol_estrogen_receptor_case.json",
                    "configs/caffeine_adenosine_a2a_receptor_case.json",
                ]
            ),
            language="text",
        )
        st.write(
            "Para agregar un caso nuevo, copia un archivo de configuracion, "
            "cambia `case_id`, `title`, `protein.pdb_id`, "
            "`ligand.component_id` y opcionalmente `ligand.pubchem_cid`; luego "
            "registralo en `PRESETS` dentro de "
            "`src/bionemo_workbench_app.py`."
        )

    mode = st.radio(
        "Origen del caso",
        ["Preset", "Personalizado"],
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

    with st.expander("Configuracion del caso", expanded=False):
        st.json(config)

    urls = source_urls(config)
    with st.expander("Fuentes externas", expanded=True):
        if urls:
            for key, value in urls.items():
                st.code(f"{key}: {value}", language="text")
        else:
            st.warning("No hay fuentes publicas descargables configuradas.")

    approve_fetch = st.checkbox(
        "Apruebo descargar datos estructurales publicos desde RCSB/PubChem para esta ejecucion.",
        value=False,
    )
    run_button = st.button("Descargar y visualizar", type="primary", disabled=not approve_fetch)

    if run_button:
        with st.status("Ejecutando pipeline visual...", expanded=True) as status:
            st.write("Validando configuracion del caso")
            try:
                validate_config(config, fetch_requested=True)
                st.write("Creando directorio de experimento no destructivo")
                st.write("Descargando entradas publicas")
                st.write("Renderizando vistas SVG y HTML")
                saved_config_path = config_path or save_generated_config(config)
                experiment_dir, execution = run_visual_case(
                    config,
                    config_path=saved_config_path,
                    fetch_requested=True,
                )
            except Exception as exc:
                status.update(label="El pipeline fallo", state="error")
                st.error(f"{type(exc).__name__}: {exc}")
            else:
                status.update(label="Pipeline completado", state="complete")
                st.success(f"Experimento creado: {experiment_dir}")
                display_experiment(experiment_dir)

    st.divider()
    experiments = list_experiments()
    if experiments:
        selected = st.selectbox(
            "Abrir experimento anterior",
            experiments,
            format_func=lambda path: path.name,
        )
        display_experiment(selected)
    else:
        st.info("Todavia no hay experimentos de docking.")


def openfold3_tab() -> None:
    st.header("Adaptador OpenFold3")
    st.caption("Usa el patron del skill BioNeMo OpenFold3 instalado, siempre con aprobacion explicita.")

    key_available = bool(os.getenv("NGC_API_KEY"))
    st.metric("NGC_API_KEY", "disponible" if key_available else "ausente")
    st.write("Crea una solicitud OpenFold3 hospedada y guardala en un directorio unico de experimento.")

    c1, c2, c3 = st.columns(3)
    output_format = c1.selectbox("Formato de salida", ["pdb", "cif"], index=0)
    diffusion_samples = c2.number_input("Muestras de difusion", min_value=1, max_value=5, value=1, step=1)
    label = c3.text_input("Etiqueta del experimento", "openfold3-proteina-ligando")

    sequence = st.text_area(
        "Secuencia de proteina",
        value="MKTVRQERLKSIVR",
        height=110,
    )
    ligand_kind = st.radio("Entrada del ligando", ["Ninguno", "CCD code", "SMILES"], horizontal=True)
    ligand_value = ""
    if ligand_kind == "CCD code":
        ligand_value = st.text_input("Codigo CCD del ligando", "AIN")
    elif ligand_kind == "SMILES":
        ligand_value = st.text_input("SMILES del ligando", "CC(=O)OC1=CC=CC=C1C(=O)O")

    effective_ligand_kind = "CCD code" if ligand_kind == "Ninguno" else ligand_kind
    effective_ligand_value = "" if ligand_kind == "Ninguno" else ligand_value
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
        with st.expander("Payload de solicitud OpenFold3", expanded=False):
            st.json(payload)

    approve_nvidia = st.checkbox(
        "Apruebo transmitir esta secuencia/ligando al endpoint hospedado NVIDIA OpenFold3.",
        value=False,
    )
    can_run = approve_nvidia and key_available and payload is not None
    if st.button("Ejecutar prediccion OpenFold3 hospedada", disabled=not can_run, type="primary"):
        with st.status("Ejecutando prediccion OpenFold3 hospedada...", expanded=True) as status:
            st.write("Guardando payload de solicitud")
            st.write("Llamando endpoint hospedado NVIDIA")
            st.write("Preservando respuesta cruda y estructuras")
            try:
                experiment_dir, execution = run_hosted_prediction(payload, label=label)
            except Exception as exc:
                status.update(label="La prediccion OpenFold3 fallo", state="error")
                st.error(f"{type(exc).__name__}: {exc}")
            else:
                status.update(label="Prediccion OpenFold3 completada", state="complete")
                st.success(f"Experimento creado: {experiment_dir}")
                st.json(execution.get("metrics", []))
                visualization = execution.get("visualization")
                if visualization and Path(visualization["html"]).exists():
                    components.html(
                        Path(visualization["html"]).read_text(encoding="utf-8"),
                        height=780,
                        scrolling=False,
                    )

    st.subheader("Adaptadores de modelos planificados")
    st.table(
        [
            {
                "adapter": "OpenFold3",
                "estado": "skill instalado",
                "funcion": "Prediccion de proteina, ligando, DNA/RNA o complejo",
            },
            {
                "adapter": "Boltz2",
                "estado": "planificado",
                "funcion": "Prediccion de estructura de proteina o complejo",
            },
            {
                "adapter": "RFDiffusion",
                "estado": "planificado",
                "funcion": "Diseno de binders de novo",
            },
            {
                "adapter": "GenMol",
                "estado": "planificado",
                "funcion": "Generar moleculas similares a aspirina/ibuprofeno",
            },
            {
                "adapter": "DiffDock/Vina",
                "estado": "planificado",
                "funcion": "Generacion y scoring de poses de docking",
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
    st.caption("Interfaz de investigacion para casos publicos proteina-ligando y adaptadores BioNeMo.")

    with st.sidebar:
        st.subheader("Entorno")
        st.code(user_safe_path(ROOT), language="text")
        st.write(f"Python: `{user_safe_path(sys.executable)}`")
        st.write(f"NGC_API_KEY: `{'disponible' if os.getenv('NGC_API_KEY') else 'ausente'}`")
        st.write("Esta app no lee el contenido de `.env`.")

    tabs = st.tabs(["Docking", "Skills BioNeMo"])
    with tabs[0]:
        docking_tab()
    with tabs[1]:
        openfold3_tab()

    st.divider()
    st.caption(
        "Uso exclusivo de investigacion. Los resultados computacionales son "
        "hipotesis, no diagnostico, terapia, validacion clinica ni prueba "
        "experimental."
    )


if __name__ == "__main__":
    main()
