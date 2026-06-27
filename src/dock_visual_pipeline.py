from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import math
import re
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any


ARTIFACT_ROOT = Path("artifacts/docking")
RCSB_PDB_URL = "https://files.rcsb.org/download/{pdb_id}.pdb"
RCSB_LIGAND_URL = (
    "https://files.rcsb.org/ligands/download/{component_id}_ideal.sdf"
)
PUBCHEM_SDF_URL = (
    "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/"
    "{cid}/SDF?record_type=3d"
)

WATER_NAMES = {"HOH", "WAT", "DOD"}
PROTEIN_ATOM_NAMES = {"CA"}
ELEMENT_COLORS = {
    "C": "#8a8a8a",
    "O": "#ff1f1f",
    "N": "#2b6cff",
    "S": "#e0b000",
    "P": "#ff8a00",
    "H": "#d8d8d8",
    "F": "#2fc46d",
    "CL": "#1faf63",
    "BR": "#9b4a1a",
    "I": "#6a35a8",
}
COVALENT_RADII = {
    "H": 0.31,
    "C": 0.76,
    "N": 0.71,
    "O": 0.66,
    "F": 0.57,
    "P": 1.07,
    "S": 1.05,
    "CL": 1.02,
    "BR": 1.20,
    "I": 1.39,
}
PLACEHOLDER_VALUES = {"", "...", "todo", "tbd", "replace-me", "replace_me"}


@dataclass(frozen=True)
class Atom:
    serial: int
    name: str
    element: str
    x: float
    y: float
    z: float
    record: str = "ATOM"
    residue_name: str = ""
    chain_id: str = ""
    residue_number: str = ""


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def timestamp_id() -> str:
    return utc_now().strftime("%Y%m%dT%H%M%SZ")


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower())
    return slug.strip("-") or "experiment"


def read_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def is_placeholder(value: Any) -> bool:
    if value is None:
        return True
    return str(value).strip().lower() in PLACEHOLDER_VALUES


def validate_config(config: dict[str, Any], fetch_requested: bool) -> None:
    errors: list[str] = []
    protein = config.get("protein")
    ligand = config.get("ligand")

    if not isinstance(protein, dict):
        errors.append("Missing required object: protein")
        protein = {}
    if not isinstance(ligand, dict):
        errors.append("Missing required object: ligand")
        ligand = {}

    protein_pdb_id = protein.get("pdb_id")
    protein_path = protein.get("path")
    if is_placeholder(protein_pdb_id) and is_placeholder(protein_path):
        errors.append("Set protein.pdb_id for fetching or protein.path for local visualization")
    if fetch_requested and is_placeholder(protein_pdb_id):
        errors.append("Set protein.pdb_id before using --fetch")

    component_id = ligand.get("component_id")
    pubchem_cid = ligand.get("pubchem_cid")
    if not is_placeholder(component_id):
        if not re.fullmatch(r"[A-Za-z0-9]{1,8}", str(component_id).strip()):
            errors.append("ligand.component_id must look like an RCSB component code, for example AIN or IBP")
    elif is_placeholder(pubchem_cid):
        errors.append("Set ligand.component_id and/or ligand.pubchem_cid")
    elif "component_id" in ligand:
        errors.append("Replace placeholder ligand.component_id or remove the field")

    if errors:
        detail = "\n- ".join(errors)
        raise ValueError(f"Invalid case configuration:\n- {detail}")


def write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_experiment_dir(case_id: str, explicit_id: str | None) -> Path:
    run_id = explicit_id or f"{slugify(case_id)}-{timestamp_id()}"
    return ARTIFACT_ROOT / run_id


def ensure_new_dir(path: Path) -> None:
    if path.exists():
        raise FileExistsError(
            f"Refusing to overwrite existing experiment directory: {path}"
        )
    path.mkdir(parents=True)


def request_url(url: str, output_path: Path, timeout: int = 90) -> dict[str, Any]:
    started = time.monotonic()
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "bionemo-poc-dock-visual-pipeline/0.1"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read()
            status = getattr(response, "status", None)
            headers = dict(response.headers.items())
    except urllib.error.HTTPError as exc:
        output_path.write_bytes(exc.read())
        return {
            "url": url,
            "ok": False,
            "http_status": exc.code,
            "duration_seconds": round(time.monotonic() - started, 3),
            "path": str(output_path),
            "error": str(exc),
        }
    output_path.write_bytes(body)
    return {
        "url": url,
        "ok": True,
        "http_status": status,
        "duration_seconds": round(time.monotonic() - started, 3),
        "path": str(output_path),
        "bytes": len(body),
        "content_type": headers.get("Content-Type"),
    }


def source_urls(config: dict[str, Any]) -> dict[str, str]:
    protein = config.get("protein", {})
    ligand = config.get("ligand", {})
    urls: dict[str, str] = {}

    pdb_id = protein.get("pdb_id")
    if pdb_id:
        urls["protein_pdb"] = RCSB_PDB_URL.format(pdb_id=str(pdb_id).upper())

    component_id = ligand.get("component_id")
    if component_id:
        urls["ligand_rcsb_sdf"] = RCSB_LIGAND_URL.format(
            component_id=str(component_id).upper()
        )

    pubchem_cid = ligand.get("pubchem_cid")
    if pubchem_cid:
        urls["ligand_pubchem_sdf"] = PUBCHEM_SDF_URL.format(cid=pubchem_cid)

    return urls


def fetch_inputs(config: dict[str, Any], experiment_dir: Path) -> dict[str, Any]:
    raw_dir = experiment_dir / "raw"
    raw_dir.mkdir()
    fetched: dict[str, Any] = {}
    urls = source_urls(config)

    if "protein_pdb" in urls:
        pdb_id = str(config["protein"]["pdb_id"]).upper()
        fetched["protein_pdb"] = request_url(
            urls["protein_pdb"],
            raw_dir / f"{pdb_id}.pdb",
        )

    if "ligand_rcsb_sdf" in urls:
        component_id = str(config["ligand"]["component_id"]).upper()
        fetched["ligand_rcsb_sdf"] = request_url(
            urls["ligand_rcsb_sdf"],
            raw_dir / f"{component_id}_ideal.sdf",
        )

    if "ligand_pubchem_sdf" in urls:
        pubchem_cid = str(config["ligand"]["pubchem_cid"])
        fetched["ligand_pubchem_sdf"] = request_url(
            urls["ligand_pubchem_sdf"],
            raw_dir / f"pubchem_cid_{pubchem_cid}.sdf",
        )

    return fetched


def infer_element(atom_name: str, element_field: str = "") -> str:
    element = element_field.strip().upper()
    if element:
        return element
    letters = re.sub(r"[^A-Za-z]", "", atom_name).upper()
    if len(letters) >= 2 and letters[:2] in COVALENT_RADII:
        return letters[:2]
    return letters[:1] or "C"


def parse_pdb(path: Path) -> tuple[list[Atom], list[Atom], list[tuple[int, int]]]:
    protein_atoms: list[Atom] = []
    hetero_atoms: list[Atom] = []
    conect: list[tuple[int, int]] = []

    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        record = line[:6].strip()
        if record in {"ATOM", "HETATM"}:
            try:
                serial = int(line[6:11])
                name = line[12:16].strip()
                residue_name = line[17:20].strip()
                chain_id = line[21].strip()
                residue_number = line[22:27].strip()
                x = float(line[30:38])
                y = float(line[38:46])
                z = float(line[46:54])
            except (ValueError, IndexError):
                continue
            atom = Atom(
                serial=serial,
                name=name,
                element=infer_element(name, line[76:78] if len(line) >= 78 else ""),
                x=x,
                y=y,
                z=z,
                record=record,
                residue_name=residue_name,
                chain_id=chain_id,
                residue_number=residue_number,
            )
            if record == "ATOM" and name in PROTEIN_ATOM_NAMES:
                protein_atoms.append(atom)
            elif record == "HETATM" and residue_name not in WATER_NAMES:
                hetero_atoms.append(atom)
        elif record == "CONECT":
            fields = line.split()
            if len(fields) < 3:
                continue
            try:
                source = int(fields[1])
                for target_text in fields[2:]:
                    target = int(target_text)
                    if source < target:
                        conect.append((source, target))
            except ValueError:
                continue

    return protein_atoms, hetero_atoms, conect


def parse_sdf(path: Path) -> tuple[list[Atom], list[tuple[int, int]]]:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    if len(lines) < 4:
        return [], []
    counts = lines[3]
    try:
        atom_count = int(counts[0:3])
        bond_count = int(counts[3:6])
    except ValueError:
        return [], []

    atoms: list[Atom] = []
    bonds: list[tuple[int, int]] = []
    atom_start = 4
    for index in range(atom_count):
        line = lines[atom_start + index]
        try:
            x = float(line[0:10])
            y = float(line[10:20])
            z = float(line[20:30])
        except ValueError:
            continue
        element = line[31:34].strip().upper() or "C"
        atoms.append(
            Atom(
                serial=index + 1,
                name=element,
                element=element,
                x=x,
                y=y,
                z=z,
                record="SDF",
            )
        )

    bond_start = atom_start + atom_count
    for index in range(bond_count):
        line = lines[bond_start + index]
        try:
            a = int(line[0:3])
            b = int(line[3:6])
        except ValueError:
            continue
        if a != b:
            bonds.append((min(a, b), max(a, b)))

    return atoms, sorted(set(bonds))


def distance(atom_a: Atom, atom_b: Atom) -> float:
    return math.sqrt(
        (atom_a.x - atom_b.x) ** 2
        + (atom_a.y - atom_b.y) ** 2
        + (atom_a.z - atom_b.z) ** 2
    )


def infer_bonds(atoms: list[Atom]) -> list[tuple[int, int]]:
    bonds: list[tuple[int, int]] = []
    for i, atom_a in enumerate(atoms):
        radius_a = COVALENT_RADII.get(atom_a.element, 0.76)
        for atom_b in atoms[i + 1 :]:
            radius_b = COVALENT_RADII.get(atom_b.element, 0.76)
            cutoff = radius_a + radius_b + 0.45
            if distance(atom_a, atom_b) <= cutoff:
                bonds.append((atom_a.serial, atom_b.serial))
    return bonds


def center_atoms(atoms: list[Atom]) -> tuple[float, float, float]:
    if not atoms:
        return 0.0, 0.0, 0.0
    return (
        sum(atom.x for atom in atoms) / len(atoms),
        sum(atom.y for atom in atoms) / len(atoms),
        sum(atom.z for atom in atoms) / len(atoms),
    )


def translate_atoms(
    atoms: list[Atom],
    target_center: tuple[float, float, float],
) -> list[Atom]:
    source_center = center_atoms(atoms)
    dx = target_center[0] - source_center[0]
    dy = target_center[1] - source_center[1]
    dz = target_center[2] - source_center[2]
    return [
        Atom(
            serial=atom.serial,
            name=atom.name,
            element=atom.element,
            x=atom.x + dx,
            y=atom.y + dy,
            z=atom.z + dz,
            record=atom.record,
            residue_name=atom.residue_name,
            chain_id=atom.chain_id,
            residue_number=atom.residue_number,
        )
        for atom in atoms
    ]


def renumber_atoms(
    atoms: list[Atom],
    bonds: list[tuple[int, int]],
    start_serial: int,
) -> tuple[list[Atom], list[tuple[int, int]]]:
    serial_map = {
        atom.serial: start_serial + index for index, atom in enumerate(atoms)
    }
    renumbered_atoms = [
        Atom(
            serial=serial_map[atom.serial],
            name=atom.name,
            element=atom.element,
            x=atom.x,
            y=atom.y,
            z=atom.z,
            record=atom.record,
            residue_name=atom.residue_name,
            chain_id=atom.chain_id,
            residue_number=atom.residue_number,
        )
        for atom in atoms
    ]
    renumbered_bonds = [
        (serial_map[a], serial_map[b])
        for a, b in bonds
        if a in serial_map and b in serial_map
    ]
    return renumbered_atoms, renumbered_bonds


def select_ligand_pose(
    config: dict[str, Any],
    experiment_dir: Path,
    protein_atoms: list[Atom],
    hetero_atoms: list[Atom],
    conect: list[tuple[int, int]],
) -> tuple[list[Atom], list[tuple[int, int]], str]:
    ligand = config.get("ligand", {})
    component_id = str(ligand.get("component_id", "")).upper()
    if component_id:
        pose_atoms = [
            atom for atom in hetero_atoms if atom.residue_name.upper() == component_id
        ]
        if pose_atoms:
            serials = {atom.serial for atom in pose_atoms}
            bonds = [
                pair for pair in conect if pair[0] in serials and pair[1] in serials
            ]
            if not bonds:
                bonds = infer_bonds(pose_atoms)
            return pose_atoms, bonds, "protein_hetatm_pose"

    raw_dir = experiment_dir / "raw"
    candidates = sorted(raw_dir.glob("*.sdf")) if raw_dir.exists() else []
    if candidates:
        atoms, bonds = parse_sdf(candidates[0])
        if atoms:
            target = center_atoms(protein_atoms) if protein_atoms else (0.0, 0.0, 0.0)
            translated = translate_atoms(atoms, target)
            max_serial = max((atom.serial for atom in protein_atoms), default=0)
            renumbered, renumbered_bonds = renumber_atoms(
                translated,
                bonds,
                max_serial + 1,
            )
            return renumbered, renumbered_bonds, "external_sdf_not_docked"

    return [], [], "missing_ligand_pose"


def atom_to_dict(atom: Atom) -> dict[str, Any]:
    return {
        "serial": atom.serial,
        "name": atom.name,
        "element": atom.element,
        "x": round(atom.x, 4),
        "y": round(atom.y, 4),
        "z": round(atom.z, 4),
        "record": atom.record,
        "residue_name": atom.residue_name,
        "chain_id": atom.chain_id,
        "residue_number": atom.residue_number,
    }


def rotate_point(
    atom: Atom,
    center: tuple[float, float, float],
    angle_z: float = math.radians(-32),
    angle_x: float = math.radians(58),
) -> tuple[float, float, float]:
    x = atom.x - center[0]
    y = atom.y - center[1]
    z = atom.z - center[2]

    x2 = x * math.cos(angle_z) - y * math.sin(angle_z)
    y2 = x * math.sin(angle_z) + y * math.cos(angle_z)
    z2 = z

    y3 = y2 * math.cos(angle_x) - z2 * math.sin(angle_x)
    z3 = y2 * math.sin(angle_x) + z2 * math.cos(angle_x)
    return x2, y3, z3


def svg_project(
    atoms: list[Atom],
    width: int,
    height: int,
) -> tuple[dict[int, tuple[float, float, float]], float]:
    center = center_atoms(atoms)
    rotated = [rotate_point(atom, center) for atom in atoms]
    if not rotated:
        return {}, 1.0

    min_x = min(point[0] for point in rotated)
    max_x = max(point[0] for point in rotated)
    min_y = min(point[1] for point in rotated)
    max_y = max(point[1] for point in rotated)
    span_x = max(max_x - min_x, 1.0)
    span_y = max(max_y - min_y, 1.0)
    scale = min((width - 160) / span_x, (height - 170) / span_y)

    positions: dict[int, tuple[float, float, float]] = {}
    for atom, (x, y, z) in zip(atoms, rotated):
        sx = (x - (min_x + max_x) / 2.0) * scale + width / 2.0
        sy = height / 2.0 - (y - (min_y + max_y) / 2.0) * scale + 20
        positions[atom.serial] = (sx, sy, z)
    return positions, scale


def render_svg(
    output_path: Path,
    title: str,
    subtitle: str,
    protein_atoms: list[Atom],
    ligand_atoms: list[Atom],
    ligand_bonds: list[tuple[int, int]],
) -> None:
    width = 980
    height = 760
    all_atoms = protein_atoms + ligand_atoms
    positions, _scale = svg_project(all_atoms, width, height)
    ligand_serials = {atom.serial for atom in ligand_atoms}
    z_values = [positions[atom.serial][2] for atom in all_atoms if atom.serial in positions]
    min_z = min(z_values) if z_values else 0.0
    max_z = max(z_values) if z_values else 1.0
    z_span = max(max_z - min_z, 1.0)

    def depth_opacity(atom: Atom, base: float) -> float:
        z = positions.get(atom.serial, (0, 0, min_z))[2]
        return max(0.18, min(0.95, base + 0.35 * ((z - min_z) / z_span)))

    lines: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        f'<text x="{width / 2}" y="34" text-anchor="middle" font-size="24" font-family="Arial, sans-serif" font-weight="700">{html.escape(title)}</text>',
        f'<text x="{width / 2}" y="60" text-anchor="middle" font-size="18" font-family="Arial, sans-serif" font-weight="700">{html.escape(subtitle)}</text>',
    ]

    for offset in range(0, 520, 52):
        x1 = 100 + offset
        y1 = 650
        x2 = 330 + offset
        y2 = 500
        lines.append(
            f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#c6c6c6" stroke-width="1"/>'
        )
        lines.append(
            f'<line x1="{x1}" y1="{y1}" x2="{x1 + 300}" y2="{y1}" stroke="#d4d4d4" stroke-width="1"/>'
        )

    for atom in protein_atoms:
        x, y, _z = positions.get(atom.serial, (0, 0, 0))
        opacity = depth_opacity(atom, 0.22)
        lines.append(
            f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3.2" fill="#8b8b8b" fill-opacity="{opacity:.2f}"/>'
        )

    serial_to_atom = {atom.serial: atom for atom in ligand_atoms}
    for a, b in ligand_bonds:
        if a not in ligand_serials or b not in ligand_serials:
            continue
        if a not in positions or b not in positions:
            continue
        x1, y1, _z1 = positions[a]
        x2, y2, _z2 = positions[b]
        lines.append(
            f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" stroke="#545454" stroke-width="3" stroke-linecap="round"/>'
        )

    for atom in ligand_atoms:
        x, y, _z = positions.get(atom.serial, (0, 0, 0))
        color = ELEMENT_COLORS.get(atom.element, "#8a8a8a")
        radius = 7.5 if atom.element != "H" else 4.5
        lines.append(
            f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{radius}" fill="{color}" stroke="#222222" stroke-width="0.8"/>'
        )

    legend_x = width - 250
    legend_y = 90
    lines.extend(
        [
            f'<rect x="{legend_x}" y="{legend_y}" width="190" height="112" rx="6" fill="#ffffff" stroke="#c8c8c8"/>',
            f'<circle cx="{legend_x + 24}" cy="{legend_y + 25}" r="7" fill="#8b8b8b"/>',
            f'<text x="{legend_x + 50}" y="{legend_y + 31}" font-size="14" font-family="Arial, sans-serif">protein residues</text>',
            f'<circle cx="{legend_x + 24}" cy="{legend_y + 55}" r="7" fill="#8a8a8a"/>',
            f'<text x="{legend_x + 50}" y="{legend_y + 61}" font-size="14" font-family="Arial, sans-serif">carbon (C)</text>',
            f'<circle cx="{legend_x + 24}" cy="{legend_y + 85}" r="7" fill="#ff1f1f"/>',
            f'<text x="{legend_x + 50}" y="{legend_y + 91}" font-size="14" font-family="Arial, sans-serif">oxygen (O)</text>',
        ]
    )

    if not ligand_atoms:
        lines.append(
            f'<text x="{width / 2}" y="{height - 44}" text-anchor="middle" font-size="18" font-family="Arial, sans-serif" fill="#9b1c1c">No ligand pose found. Fetch or provide a docked/result structure.</text>'
        )

    lines.append("</svg>\n")
    output_path.write_text("\n".join(lines), encoding="utf-8")


def render_html(
    output_path: Path,
    title: str,
    subtitle: str,
    protein_atoms: list[Atom],
    ligand_atoms: list[Atom],
    ligand_bonds: list[tuple[int, int]],
) -> None:
    payload = {
        "title": title,
        "subtitle": subtitle,
        "proteinAtoms": [atom_to_dict(atom) for atom in protein_atoms],
        "ligandAtoms": [atom_to_dict(atom) for atom in ligand_atoms],
        "ligandBonds": ligand_bonds,
        "elementColors": ELEMENT_COLORS,
    }
    payload_json = (
        json.dumps(payload)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    html_text = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(title)}</title>
  <style>
    body {{ margin: 0; font-family: Arial, sans-serif; background: #ffffff; color: #111; }}
    header {{ padding: 16px 20px 4px; text-align: center; }}
    h1 {{ font-size: 22px; line-height: 1.1; margin: 0; }}
    h2 {{ font-size: 18px; line-height: 1.1; margin: 2px 0 0; }}
    #stage {{ display: block; width: 100vw; height: calc(100vh - 78px); cursor: grab; }}
    #legend {{ position: fixed; top: 72px; right: 18px; padding: 10px 12px; border: 1px solid #c8c8c8; border-radius: 6px; background: rgba(255,255,255,.92); font-size: 13px; }}
    .row {{ display: flex; gap: 8px; align-items: center; margin: 4px 0; }}
    .dot {{ width: 13px; height: 13px; border-radius: 50%; display: inline-block; }}
  </style>
</head>
<body>
  <header><h1></h1><h2></h2></header>
  <canvas id="stage"></canvas>
  <div id="legend">
    <div class="row"><span class="dot" style="background:#8b8b8b"></span><span>protein residues</span></div>
    <div class="row"><span class="dot" style="background:#8a8a8a"></span><span>carbon (C)</span></div>
    <div class="row"><span class="dot" style="background:#ff1f1f"></span><span>oxygen (O)</span></div>
  </div>
  <script id="dock-data" type="application/json">{payload_json}</script>
  <script>
    const data = JSON.parse(document.getElementById('dock-data').textContent);
    document.querySelector('h1').textContent = data.title;
    document.querySelector('h2').textContent = data.subtitle;
    const canvas = document.getElementById('stage');
    const ctx = canvas.getContext('2d');
    let angleX = 0.98;
    let angleZ = -0.56;
    let dragging = false;
    let lastX = 0;
    let lastY = 0;

    function resize() {{
      canvas.width = Math.floor(window.innerWidth * window.devicePixelRatio);
      canvas.height = Math.floor((window.innerHeight - 78) * window.devicePixelRatio);
      canvas.style.height = `${{window.innerHeight - 78}}px`;
      render();
    }}

    function center(atoms) {{
      if (!atoms.length) return {{x: 0, y: 0, z: 0}};
      return atoms.reduce((acc, atom) => {{
        acc.x += atom.x / atoms.length;
        acc.y += atom.y / atoms.length;
        acc.z += atom.z / atoms.length;
        return acc;
      }}, {{x: 0, y: 0, z: 0}});
    }}

    function rotate(atom, c) {{
      const x = atom.x - c.x;
      const y = atom.y - c.y;
      const z = atom.z - c.z;
      const x2 = x * Math.cos(angleZ) - y * Math.sin(angleZ);
      const y2 = x * Math.sin(angleZ) + y * Math.cos(angleZ);
      const y3 = y2 * Math.cos(angleX) - z * Math.sin(angleX);
      const z3 = y2 * Math.sin(angleX) + z * Math.cos(angleX);
      return {{x: x2, y: y3, z: z3, atom}};
    }}

    function render() {{
      const atoms = data.proteinAtoms.concat(data.ligandAtoms);
      const dpr = window.devicePixelRatio;
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      if (!atoms.length) return;
      const c = center(atoms);
      const rotated = atoms.map(atom => rotate(atom, c));
      const xs = rotated.map(p => p.x);
      const ys = rotated.map(p => p.y);
      const zs = rotated.map(p => p.z);
      const spanX = Math.max(Math.max(...xs) - Math.min(...xs), 1);
      const spanY = Math.max(Math.max(...ys) - Math.min(...ys), 1);
      const scale = Math.min((canvas.width - 170 * dpr) / spanX, (canvas.height - 130 * dpr) / spanY);
      const midX = (Math.max(...xs) + Math.min(...xs)) / 2;
      const midY = (Math.max(...ys) + Math.min(...ys)) / 2;
      const minZ = Math.min(...zs);
      const maxZ = Math.max(...zs);
      const zSpan = Math.max(maxZ - minZ, 1);
      const bySerial = new Map();
      for (const p of rotated) {{
        bySerial.set(p.atom.serial, {{
          x: (p.x - midX) * scale + canvas.width / 2,
          y: canvas.height / 2 - (p.y - midY) * scale,
          z: p.z,
          atom: p.atom,
        }});
      }}
      ctx.strokeStyle = '#d0d0d0';
      ctx.lineWidth = dpr;
      for (let i = -5; i <= 5; i++) {{
        ctx.beginPath();
        ctx.moveTo(canvas.width * .18, canvas.height * (.25 + i * .055));
        ctx.lineTo(canvas.width * .82, canvas.height * (.25 + i * .055));
        ctx.stroke();
      }}
      for (const atom of data.proteinAtoms) {{
        const p = bySerial.get(atom.serial);
        const alpha = 0.20 + 0.38 * ((p.z - minZ) / zSpan);
        ctx.globalAlpha = alpha;
        ctx.fillStyle = '#8b8b8b';
        ctx.beginPath();
        ctx.arc(p.x, p.y, 3.2 * dpr, 0, Math.PI * 2);
        ctx.fill();
      }}
      ctx.globalAlpha = 1;
      ctx.lineWidth = 3 * dpr;
      ctx.strokeStyle = '#555';
      for (const [a, b] of data.ligandBonds) {{
        const pa = bySerial.get(a);
        const pb = bySerial.get(b);
        if (!pa || !pb) continue;
        ctx.beginPath();
        ctx.moveTo(pa.x, pa.y);
        ctx.lineTo(pb.x, pb.y);
        ctx.stroke();
      }}
      for (const atom of data.ligandAtoms) {{
        const p = bySerial.get(atom.serial);
        ctx.fillStyle = data.elementColors[atom.element] || '#8a8a8a';
        ctx.strokeStyle = '#222';
        ctx.lineWidth = dpr;
        ctx.beginPath();
        ctx.arc(p.x, p.y, (atom.element === 'H' ? 4.5 : 7.5) * dpr, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
      }}
      ctx.globalAlpha = 1;
    }}

    canvas.addEventListener('pointerdown', event => {{
      dragging = true;
      canvas.setPointerCapture(event.pointerId);
      lastX = event.clientX;
      lastY = event.clientY;
    }});
    canvas.addEventListener('pointermove', event => {{
      if (!dragging) return;
      angleZ += (event.clientX - lastX) * 0.008;
      angleX += (event.clientY - lastY) * 0.008;
      lastX = event.clientX;
      lastY = event.clientY;
      render();
    }});
    canvas.addEventListener('pointerup', () => {{ dragging = false; }});
    window.addEventListener('resize', resize);
    resize();
  </script>
</body>
</html>
"""
    output_path.write_text(html_text, encoding="utf-8")


def collect_checksums(experiment_dir: Path) -> dict[str, str]:
    checksums: dict[str, str] = {}
    for path in sorted(experiment_dir.rglob("*")):
        if path.is_file() and path.name != "checksums.json":
            checksums[str(path.relative_to(experiment_dir))] = sha256_file(path)
    return checksums


def find_protein_pdb(config: dict[str, Any], experiment_dir: Path) -> Path | None:
    explicit = config.get("protein", {}).get("path")
    if explicit:
        path = Path(explicit)
        return path if path.exists() else None
    raw_dir = experiment_dir / "raw"
    candidates = sorted(raw_dir.glob("*.pdb")) if raw_dir.exists() else []
    return candidates[0] if candidates else None


def visualize(config: dict[str, Any], experiment_dir: Path) -> dict[str, Any]:
    pdb_path = find_protein_pdb(config, experiment_dir)
    if pdb_path is None:
        raise FileNotFoundError(
            "No protein PDB found. Run with --fetch or set protein.path."
        )

    protein_atoms, hetero_atoms, conect = parse_pdb(pdb_path)
    ligand_atoms, ligand_bonds, pose_source = select_ligand_pose(
        config,
        experiment_dir,
        protein_atoms,
        hetero_atoms,
        conect,
    )

    score = config.get("docking", {}).get("score")
    confidence = config.get("docking", {}).get("confidence")
    if score is not None:
        subtitle = f"Best pose (score: {score})"
    elif confidence is not None:
        subtitle = f"Best pose (confidence: {confidence})"
    elif pose_source == "external_sdf_not_docked":
        subtitle = "Ligand geometry loaded; not a docked pose"
    else:
        subtitle = f"Pose source: {pose_source}"

    title = config.get("title") or (
        f"{config.get('ligand', {}).get('name', 'Ligand')} docking to "
        f"{config.get('protein', {}).get('name', 'protein')}"
    )

    views_dir = experiment_dir / "views"
    views_dir.mkdir(exist_ok=True)
    svg_path = views_dir / "pose.svg"
    html_path = views_dir / "pose.html"
    render_svg(svg_path, title, subtitle, protein_atoms, ligand_atoms, ligand_bonds)
    render_html(html_path, title, subtitle, protein_atoms, ligand_atoms, ligand_bonds)

    summary = {
        "protein_pdb": str(pdb_path),
        "protein_residue_points": len(protein_atoms),
        "hetero_atoms_available": len(hetero_atoms),
        "ligand_atoms": len(ligand_atoms),
        "ligand_bonds": len(ligand_bonds),
        "pose_source": pose_source,
        "svg": str(svg_path),
        "html": str(html_path),
        "limitations": [
            "Visualization is technical only and is not experimental validation.",
            "If pose_source is external_sdf_not_docked, ligand coordinates are not a docking result.",
            "Docking scores or model confidence are hypotheses, not evidence of efficacy, safety, or clinical utility.",
        ],
    }
    write_json(experiment_dir / "visualization_summary.json", summary)
    return summary


def run_pipeline(args: argparse.Namespace) -> int:
    config_path = Path(args.case)
    config = read_json(config_path)
    validate_config(config, fetch_requested=bool(args.fetch))
    case_id = config.get("case_id") or config_path.stem
    experiment_dir = build_experiment_dir(str(case_id), args.experiment_id)
    ensure_new_dir(experiment_dir)

    started_at = utc_now()
    execution: dict[str, Any] = {
        "experiment_id": experiment_dir.name,
        "started_at": started_at.isoformat(),
        "case_config": str(config_path),
        "fetch_requested": bool(args.fetch),
        "visualize_requested": bool(args.visualize),
        "external_sources": source_urls(config),
        "no_secrets_expected": True,
    }
    write_json(experiment_dir / "request_metadata.json", config)

    try:
        if args.fetch:
            execution["fetch"] = fetch_inputs(config, experiment_dir)

        if args.visualize:
            execution["visualization"] = visualize(config, experiment_dir)

        execution["status"] = "succeeded"
        return_code = 0
    except Exception as exc:
        execution["status"] = "failed"
        execution["error"] = {
            "type": type(exc).__name__,
            "message": str(exc),
        }
        return_code = 1
    finally:
        finished_at = utc_now()
        execution["finished_at"] = finished_at.isoformat()
        execution["duration_seconds"] = round(
            (finished_at - started_at).total_seconds(),
            3,
        )
        write_json(experiment_dir / "execution_metadata.json", execution)
        write_json(experiment_dir / "checksums.json", collect_checksums(experiment_dir))

    print(f"Experiment: {experiment_dir}")
    print(f"Status: {execution['status']}")
    if execution.get("visualization"):
        print(f"SVG: {execution['visualization']['svg']}")
        print(f"HTML: {execution['visualization']['html']}")
    elif execution.get("error"):
        print(
            f"ERROR: {execution['error']['type']}: "
            f"{execution['error']['message']}",
            file=sys.stderr,
        )
    return return_code


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Fetch public protein/ligand inputs and render a docking-style "
            "visualization without overwriting prior experiments."
        )
    )
    parser.add_argument(
        "--case",
        required=True,
        help="Path to a JSON case configuration.",
    )
    parser.add_argument(
        "--experiment-id",
        help="Optional explicit output directory name under artifacts/docking/.",
    )
    parser.add_argument(
        "--fetch",
        action="store_true",
        help="Download public inputs declared by the case configuration.",
    )
    parser.add_argument(
        "--visualize",
        action="store_true",
        help="Render SVG and HTML views from fetched or local structures.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.fetch and not args.visualize:
        parser.error("Choose at least one action: --fetch and/or --visualize.")
    try:
        return run_pipeline(args)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
