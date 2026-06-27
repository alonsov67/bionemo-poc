from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

import requests


API_URL = (
    "https://health.api.nvidia.com/"
    "v1/biology/openfold/openfold3/predict"
)

SEQUENCE = "MKTVRQERLKSIVR"
OUTPUT_DIR = Path("artifacts/openfold3-smoke-test")


def save_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def main() -> int:
    api_key = os.getenv("NGC_API_KEY")

    if not api_key:
        print(
            "ERROR: NGC_API_KEY no está definida.",
            file=sys.stderr,
        )
        return 2

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # MSA mínimo: contiene únicamente la secuencia consultada.
    msa_content = f">query\n{SEQUENCE}"

    payload = {
        "request_id": "bionemo_openfold3_smoke_test",
        "inputs": [
            {
                "input_id": "smoke_test_1",
                "output_format": "pdb",
                "molecules": [
                    {
                        "type": "protein",
                        "id": "A",
                        "sequence": SEQUENCE,
                        "msa": {
                            "main": {
                                "a3m": {
                                    "alignment": msa_content,
                                    "format": "a3m",
                                }
                            }
                        },
                    }
                ],
            }
        ],
    }

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    print(f"Invocando OpenFold3 para {len(SEQUENCE)} residuos...")

    response: requests.Response | None = None

    try:
        response = requests.post(
            API_URL,
            headers=headers,
            json=payload,
            timeout=300,
        )
        response.raise_for_status()

    except requests.Timeout:
        print(
            "ERROR: la solicitud superó los 300 segundos.",
            file=sys.stderr,
        )
        return 3

    except requests.RequestException as exc:
        print(f"ERROR HTTP: {exc}", file=sys.stderr)

        if response is not None:
            error_path = OUTPUT_DIR / "error-response.txt"
            error_path.write_text(response.text, encoding="utf-8")

            print(
                f"Respuesta del servidor guardada en {error_path}",
                file=sys.stderr,
            )

        return 4

    try:
        result = response.json()
    except ValueError:
        raw_path = OUTPUT_DIR / "invalid-json-response.txt"
        raw_path.write_text(response.text, encoding="utf-8")

        print(
            f"ERROR: NVIDIA no devolvió JSON. Revisa {raw_path}",
            file=sys.stderr,
        )
        return 5

    response_path = OUTPUT_DIR / "response.json"
    save_json(response_path, result)

    try:
        samples = result["outputs"][0]["structures_with_scores"]
    except (KeyError, IndexError, TypeError):
        print(
            "ERROR: la respuesta no contiene structures_with_scores.",
            file=sys.stderr,
        )
        print(f"Revisa {response_path}", file=sys.stderr)
        return 6

    if not samples:
        print(
            "ERROR: NVIDIA devolvió cero estructuras.",
            file=sys.stderr,
        )
        return 7

    for index, sample in enumerate(samples, start=1):
        file_format = sample.get("format", "pdb")
        structure = sample.get("structure")

        if not structure:
            print(
                f"ERROR: la estructura {index} está vacía.",
                file=sys.stderr,
            )
            return 8

        structure_path = (
            OUTPUT_DIR
            / f"openfold3_structure_{index}.{file_format}"
        )
        structure_path.write_text(structure, encoding="utf-8")

        metrics = {
            "confidence_score": sample.get("confidence_score"),
            "complex_plddt_score": sample.get(
                "complex_plddt_score"
            ),
            "ptm_score": sample.get("ptm_score"),
            "iptm_score": sample.get("iptm_score"),
            "complex_pde_score": sample.get(
                "complex_pde_score"
            ),
        }

        print(f"\nEstructura guardada: {structure_path}")
        print("Métricas:")
        print(json.dumps(metrics, indent=2))

    print(f"\nRespuesta completa: {response_path}")
    print("Prueba técnica completada correctamente.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())