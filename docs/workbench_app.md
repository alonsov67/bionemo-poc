# Guia de la aplicacion BioNeMo PoC Workbench

Esta guia explica como usar la aplicacion local Streamlit paso a paso, sin
necesidad de programar para los casos basicos.

## Que es la app

La app `BioNeMo PoC Workbench` es una interfaz local para:

- escoger casos publicos proteina-ligando;
- descargar datos desde RCSB/PubChem con aprobacion explicita;
- visualizar estructuras en HTML interactivo;
- preparar y ejecutar solicitudes OpenFold3 hospedadas en NVIDIA;
- conservar artefactos reproducibles por experimento.

La app corre en tu maquina. Por defecto se abre en:

```text
http://localhost:8501
```

## Antes de empezar

Necesitas:

1. Haber clonado el repositorio.
2. Tener Conda instalado.
3. Tener el ambiente `salud_ai` creado.
4. Haber instalado `requests` y `streamlit`.
5. Tener `NGC_API_KEY` disponible solo si vas a usar OpenFold3 hospedado.

Ejemplo de preparacion:

```bash
cd "$HOME/Projects/bionemo-poc"
conda activate salud_ai
pip install requests streamlit
```

Comprueba el ambiente:

```bash
which python
python --version
```

## API key NVIDIA

Para docking visual con RCSB/PubChem no necesitas API key NVIDIA.

Para OpenFold3 hospedado si necesitas `NGC_API_KEY`.

Obtencion:

1. Inicia sesion en <https://ngc.nvidia.com/signin>.
2. Abre <https://org.ngc.nvidia.com/setup/api-keys>.
3. Genera una Personal Key.
4. Guarda la key en un gestor seguro.

Registro local recomendado:

```bash
export NGC_API_KEY="pega-tu-api-key-aqui"
```

Comprueba presencia sin mostrar el secreto:

```bash
test -n "$NGC_API_KEY" \
  && echo "NGC_API_KEY disponible" \
  || echo "NGC_API_KEY ausente"
```

No pegues la key en codigo, Markdown, notebooks, issues, commits ni capturas.

## Iniciar la app

Desde la raiz del proyecto:

```bash
conda activate salud_ai
streamlit run src/bionemo_workbench_app.py
```

Si prefieres no activar Conda:

```bash
conda run -n salud_ai streamlit run src/bionemo_workbench_app.py
```

Abre la URL que muestre Streamlit, normalmente:

```text
http://localhost:8501
```

## Pestaña Docking

Esta pestaña sirve para casos proteina-ligando publicos.

### Usar un preset

1. En `Case source`, deja `Preset`.
2. En `Preset`, elige:
   - `Aspirin + COX-2`
   - `Ibuprofen + COX-2`
3. Abre `External sources` y revisa las URLs.
4. Marca:

```text
I approve downloading public structural data from RCSB/PubChem for this run.
```

5. Presiona `Fetch and visualize`.

### Resultado esperado

La app crea un directorio:

```text
artifacts/docking/<experiment-id>/
```

Contiene:

```text
raw/
views/
request_metadata.json
execution_metadata.json
visualization_summary.json
checksums.json
```

La visualizacion interactiva queda en:

```text
views/pose.html
```

La imagen estatica queda en:

```text
views/pose.svg
```

### Crear un caso custom

1. Cambia `Case source` a `Custom`.
2. Escribe:
   - nombre de proteina;
   - RCSB PDB ID;
   - nombre de ligando;
   - RCSB component ID;
   - PubChem CID.
3. Revisa el JSON en `Case configuration`.
4. Aprueba descarga publica.
5. Ejecuta.

El JSON generado se guarda bajo:

```text
configs/generated/
```

## Pestaña BioNeMo Skills

Esta pestaña prepara llamadas OpenFold3.

### Requisitos

Debe aparecer:

```text
NGC_API_KEY: available
```

Si aparece `missing`, vuelve a tu terminal, exporta la key y reinicia
Streamlit.

### Ejecutar OpenFold3

1. Escribe una secuencia de proteina.
2. Escoge `Output format`: `pdb` o `cif`.
3. Escoge `Diffusion samples`: de 1 a 5.
4. Opcionalmente agrega ligando:
   - `CCD code`
   - `SMILES`
5. Revisa el payload JSON.
6. Marca la aprobacion para enviar esa informacion a NVIDIA.
7. Presiona `Run hosted OpenFold3 prediction`.

### Artefactos OpenFold3

Cada ejecucion crea:

```text
artifacts/openfold3/<experiment-id>/
```

Incluye:

```text
request_payload.json
response.json
metrics.json
structures/
views/
execution_metadata.json
checksums.json
```

Si el formato es `pdb`, la app intenta generar tambien una vista HTML/SVG.

## Como interpretar la visualizacion

La app muestra:

- residuos/proteina como puntos grises;
- ligando como atomos coloreados;
- enlaces del ligando cuando estan disponibles;
- metadatos del experimento;
- fuente de pose.

Si ves:

```text
external_sdf_not_docked
```

significa que la geometria del ligando viene de un SDF externo y no de una pose
calculada por docking. Sirve para visualizacion tecnica, no para conclusion
cientifica.

## Como extender la app

Opciones recomendadas:

1. Nuevo preset:
   - crea un JSON en `configs/`;
   - agregalo a `PRESETS` en `src/bionemo_workbench_app.py`.
2. Nuevo motor o skill:
   - crea un modulo adaptador en `src/`;
   - usa directorios unicos bajo `artifacts/`;
   - guarda request, response, estructuras, metricas y checksums.
3. Nueva visualizacion:
   - reutiliza funciones de `src/dock_visual_pipeline.py`;
   - agrega otra pestaña o seccion en Streamlit.

Adaptadores previstos:

- Boltz2 para prediccion estructural.
- RFDiffusion para diseno de binders.
- GenMol para generar moleculas similares a una referencia.
- DiffDock o AutoDock Vina para docking real.

## Errores comunes

### `streamlit: command not found`

Instala Streamlit dentro del ambiente:

```bash
conda activate salud_ai
pip install streamlit
```

### `NGC_API_KEY: missing`

Exporta la key en la misma terminal antes de iniciar la app:

```bash
export NGC_API_KEY="pega-tu-api-key-aqui"
streamlit run src/bionemo_workbench_app.py
```

### `No protein PDB found`

Revisa que el caso tenga:

```json
"protein": {
  "pdb_id": "5F19"
}
```

Tambien revisa que hayas aprobado `--fetch` o la casilla de descarga publica.

### `component_id` aparece como `...`

Reemplazalo por un codigo real de RCSB, por ejemplo:

```text
AIN  aspirin
IBP  ibuprofen
```

## Seguridad

- No subas `.env`.
- No muestres `NGC_API_KEY`.
- No envies datos privados a endpoints hospedados sin permiso.
- No uses predicciones como evidencia clinica o experimental.

## Nota sobre IA generativa

Esta aplicacion y su documentacion fueron desarrolladas con asistencia de IA
generativa usando Codex basado en GPT-5, con nivel alto de razonamiento.
