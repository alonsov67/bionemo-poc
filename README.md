# BioNeMo PoC

Proof of concept para experimentar con modelos científicos NVIDIA BioNeMo/NIM,
visualización proteína-ligando y adaptadores de predicción como OpenFold3.

Este proyecto está pensado como un laboratorio local reproducible: una persona
puede clonar el repositorio, crear un ambiente Conda, registrar su API key de
NVIDIA de forma segura, abrir una app Streamlit y probar casos públicos como
aspirina o ibuprofeno con COX-2.

> Este repositorio es experimental. No es un sistema clínico, no valida
> terapias y no debe usarse para diagnóstico, tratamiento, seguridad,
> toxicidad, eficacia ni toma de decisiones clínicas.

## Capturas de la app

Pestaña para casos proteína-ligando:

![BioNeMo Workbench docking](docs/images/workbench-docking.jpg)

Pestaña para adaptadores BioNeMo/OpenFold3:

![BioNeMo Workbench skills](docs/images/workbench-skills.jpg)

## Que permite hacer

- Descargar entradas públicas desde RCSB/PubChem para casos proteína-ligando.
- Explorar presets de antiinflamatorios, hormonas/receptores y ejemplos
  relacionados con estimulantes/receptores o transportadores.
- Visualizar estructuras y poses en una vista HTML interactiva.
- Guardar cada ejecución en un directorio único, sin sobrescribir resultados.
- Preservar metadatos, checksums, respuestas crudas, estructuras y métricas.
- Construir solicitudes OpenFold3 desde una interfaz Streamlit.
- Ejecutar OpenFold3 hospedado en NVIDIA solo con aprobación explícita.
- Extender el flujo con futuros adaptadores como Boltz2, RFDiffusion, GenMol,
  DiffDock o AutoDock Vina.

## Estructura del repositorio

```text
bionemo-poc/
├── .agents/
│   └── skills/
│       └── openfold3-nim/
├── configs/
│   ├── aspirin_cox2_case.json
│   └── ibuprofen_cox2_case.json
├── docs/
│   ├── docking_pipeline.md
│   ├── workbench_app.md
│   └── images/
├── src/
│   ├── bionemo_workbench_app.py
│   ├── dock_visual_pipeline.py
│   ├── openfold3_adapter.py
│   └── openfold3_smoke.py
├── .gitignore
├── AGENTS.md
├── README.md
└── skills-lock.json
```

`artifacts/` y `.env` no deben subirse a Git. El proyecto ya los ignora con
`.gitignore`.

## Prerequisitos

Instala o ten disponible:

1. Git.
2. Anaconda o Miniconda.
3. Un editor como VS Code, opcional.
4. Una cuenta NVIDIA/NGC para usar endpoints hospedados de NVIDIA.
5. Una API key NGC/NVIDIA si vas a ejecutar OpenFold3 hospedado.

Referencias oficiales útiles:

- NVIDIA NGC API keys: <https://org.ngc.nvidia.com/setup/api-keys>
- NVIDIA NGC User Guide: <https://docs.nvidia.com/ngc/latest/ngc-user-guide.html>
- NVIDIA Biology NIM catalog: <https://build.nvidia.com/explore/biology>
- OpenFold3 NIM model card: <https://build.nvidia.com/openfold/openfold3/modelcard>

## 1. Clonar el repositorio

Escoge una carpeta dentro de tu home. Por ejemplo:

```bash
mkdir -p "$HOME/Projects"
cd "$HOME/Projects"
```

Clona el repositorio. Reemplaza `<owner>` por el usuario u organización de
GitHub donde esté publicado tu fork o copia:

```bash
git clone https://github.com/<owner>/bionemo-poc.git
cd "$HOME/Projects/bionemo-poc"
```

Comprueba que estás en la raíz del proyecto:

```bash
pwd
ls
```

Debes ver archivos como:

```text
README.md
AGENTS.md
src/
configs/
docs/
```

## 2. Crear el ambiente Conda

Este proyecto usa Conda. No usa `.venv`.

La convención del proyecto es llamar al ambiente:

```text
salud_ai
```

Crea el ambiente:

```bash
conda create -n salud_ai python=3.11 -y
```

Actívalo:

```bash
conda activate salud_ai
```

Comprueba que estás usando el Python del ambiente:

```bash
which python
python --version
```

La ruta debe apuntar a algo parecido a:

```text
.../envs/salud_ai/bin/python
```

## 3. Instalar prerequisitos Python

Instala las dependencias mínimas:

```bash
pip install requests streamlit
```

Comprueba que importan correctamente:

```bash
python -c "import requests, streamlit; print('ok')"
```

## 4. Crear una API key NVIDIA de forma segura

Solo necesitas API key para llamadas hospedadas a NVIDIA, por ejemplo
OpenFold3. La pestaña de docking que descarga datos públicos RCSB/PubChem no
requiere `NGC_API_KEY`.

Pasos generales:

1. Entra a <https://ngc.nvidia.com/signin>.
2. Ve a la zona de API keys: <https://org.ngc.nvidia.com/setup/api-keys>.
3. Genera una Personal Key.
4. Selecciona servicios compatibles con NGC Catalog y Public API Endpoints
   cuando estén disponibles para tu cuenta.
5. Copia la key una sola vez y guárdala en un gestor seguro de secretos.

NVIDIA no vuelve a mostrar la key completa después de generarla. Si la pierdes,
rota o crea una nueva.

## 5. Registrar la API key sin exponerla

Nunca pegues la API key en código, notebooks, Markdown, Git, prompts o logs.

Opción recomendada para una terminal local:

```bash
export NGC_API_KEY="pega-tu-api-key-aqui"
```

Comprueba solo si existe, sin imprimir el valor:

```bash
test -n "$NGC_API_KEY" \
  && echo "NGC_API_KEY disponible" \
  || echo "NGC_API_KEY ausente"
```

Opción con archivo local `.env`, solo si entiendes el riesgo:

```bash
cat > .env <<'EOF'
NGC_API_KEY=pega-tu-api-key-aqui
EOF
```

Antes de ejecutar la app o un script, carga ese archivo:

```bash
set -a
source .env
set +a
```

`.env` está ignorado por Git. No lo subas, no lo pegues y no lo compartas.

## 6. Validar la instalación

Desde la raíz del proyecto:

```bash
conda activate salud_ai
python -m py_compile \
  src/dock_visual_pipeline.py \
  src/openfold3_adapter.py \
  src/bionemo_workbench_app.py \
  src/openfold3_smoke.py
```

Valida los JSON de ejemplo:

```bash
for file in configs/*.json; do
  python -m json.tool "$file" >/dev/null
done
```

## 7. Ejecutar la app Streamlit

Con el ambiente activo:

```bash
conda activate salud_ai
streamlit run src/bionemo_workbench_app.py
```

Streamlit mostrará una URL local parecida a:

```text
http://localhost:8501
```

Abre esa URL en el navegador.

Si no quieres activar Conda manualmente:

```bash
conda run -n salud_ai streamlit run src/bionemo_workbench_app.py
```

## 8. Usar la pestaña Docking

Esta pestaña sirve para visualizar casos públicos proteína-ligando.

Flujo básico:

1. Abre la app.
2. Entra a la pestaña `Docking`.
3. Escoge un preset:
   - `Aspirin + COX-2`
   - `Ibuprofen + COX-2`
   - `Estradiol + estrogen receptor alpha`
   - `Dexamethasone + glucocorticoid receptor`
   - `Caffeine + adenosine A2A receptor`
   - `Methylphenidate-related ligand + dopamine transporter`
   - `Cocaine + dopamine transporter`
4. Revisa las fuentes externas que se van a descargar.
5. Marca la casilla de aprobación para descargar datos públicos.
6. Presiona `Fetch and visualize`.
7. Revisa la visualización interactiva y los metadatos.

Cada ejecución crea una carpeta nueva:

```text
artifacts/docking/<experiment-id>/
```

Dentro encontrarás:

```text
raw/
views/
request_metadata.json
execution_metadata.json
visualization_summary.json
checksums.json
```

La visualización principal queda en:

```text
views/pose.html
views/pose.svg
```

Si el ligando viene de un SDF externo y no de una pose experimental o calculada,
el pipeline lo marca como:

```text
external_sdf_not_docked
```

Eso significa que se visualiza la molécula, pero no es una pose de docking real.

## 9. Crear un caso nuevo sin programar

En la pestaña `Docking`, cambia `Case source` a `Custom`.

Completa:

- `Protein name`: nombre humano de la proteína.
- `RCSB PDB ID`: identificador público de RCSB, por ejemplo `5F19`.
- `Ligand name`: nombre del ligando, por ejemplo `ibuprofen`.
- `RCSB component ID`: código de componente, por ejemplo `IBP`.
- `PubChem CID`: identificador PubChem, por ejemplo `3672`.

Luego aprueba la descarga pública y ejecuta.

La app genera una configuración JSON temporal bajo:

```text
configs/generated/
```

## 10. Registrar un preset permanente

Si quieres que un caso aparezca siempre en el listado de la app:

1. Copia un JSON existente:

```bash
cp configs/aspirin_cox2_case.json configs/mi_ligando_mi_receptor_case.json
```

2. Edita estos campos:

```json
{
  "case_id": "mi-ligando-mi-receptor",
  "title": "Mi ligando binding to mi receptor",
  "category": "Mi categoria",
  "protein": {
    "name": "Nombre del receptor",
    "source": "rcsb_pdb",
    "pdb_id": "PDB1"
  },
  "ligand": {
    "name": "nombre del ligando",
    "component_id": "ABC",
    "pubchem_cid": 12345
  }
}
```

3. Registra el archivo en `src/bionemo_workbench_app.py`:

```python
PRESETS = [
    Preset("Mi ligando + mi receptor", CONFIG_DIR / "mi_ligando_mi_receptor_case.json"),
]
```

4. Reinicia Streamlit.

La app descargará:

- proteína/receptor desde RCSB usando `protein.pdb_id`;
- ligando ideal desde RCSB usando `ligand.component_id`;
- ligando 3D desde PubChem usando `ligand.pubchem_cid`, si está definido.

No descargará nada hasta que marques la casilla de aprobación en la app.

## 11. Usar la pestaña BioNeMo Skills

Esta pestaña prepara solicitudes OpenFold3.

Flujo básico:

1. Entra a `BioNeMo Skills`.
2. Confirma que `NGC_API_KEY` aparece como `available`.
3. Escribe una secuencia de proteína.
4. Escoge formato de salida:
   - `pdb`
   - `cif`
5. Escoge número de muestras de difusión, entre 1 y 5.
6. Opcionalmente agrega ligando:
   - `CCD code`, por ejemplo `AIN`
   - `SMILES`, por ejemplo aspirina:

```text
CC(=O)OC1=CC=CC=C1C(=O)O
```

7. Revisa el payload generado.
8. Marca la aprobación explícita para enviar esa secuencia/ligando a NVIDIA.
9. Ejecuta.

Cada predicción OpenFold3 crea una carpeta nueva:

```text
artifacts/openfold3/<experiment-id>/
```

Allí se guarda:

```text
request_payload.json
response.json
metrics.json
structures/
views/
execution_metadata.json
checksums.json
```

## 12. Ejecutar el pipeline por CLI

También puedes usar el pipeline sin Streamlit.

Ejemplo aspirina/COX-2:

```bash
conda activate salud_ai
python src/dock_visual_pipeline.py \
  --case configs/aspirin_cox2_case.json \
  --fetch \
  --visualize
```

Ejemplo ibuprofeno/COX-2:

```bash
python src/dock_visual_pipeline.py \
  --case configs/ibuprofen_cox2_case.json \
  --fetch \
  --visualize
```

`--fetch` hace llamadas externas a RCSB/PubChem. Úsalo solo con datos públicos
o datos que tengas permiso de transmitir.

## 13. Ejecutar el smoke test OpenFold3 original

El smoke test original sigue disponible:

```bash
python src/openfold3_smoke.py
```

Ese script usa la secuencia corta:

```text
MKTVRQERLKSIVR
```

Es solo una prueba técnica de API. No tiene interpretación biológica.

## 14. Como extender el proyecto

Formas simples de extenderlo:

1. Agregar nuevos casos JSON en `configs/`.
2. Crear nuevos adaptadores en `src/`.
3. Conectar un motor de docking real, por ejemplo DiffDock o AutoDock Vina.
4. Conectar generación molecular tipo GenMol.
5. Conectar predicción estructural tipo Boltz2.
6. Conectar diseño de binders tipo RFDiffusion.
7. Agregar validadores automáticos de PDB/CIF/SDF.
8. Agregar reportes reproducibles por experimento.

Contrato recomendado para nuevos adaptadores:

- crear un directorio único por ejecución;
- guardar request/input original;
- guardar respuesta cruda;
- guardar estructuras generadas;
- guardar métricas;
- guardar errores;
- guardar checksums;
- no sobrescribir artefactos anteriores;
- no guardar secretos.

## Seguridad y privacidad

Reglas obligatorias:

- No subas `.env`.
- No imprimas `NGC_API_KEY`.
- No pegues credenciales en issues, commits, notebooks o prompts.
- No transmitas datos personales, clínicos, propietarios o genómicos
  identificables sin evaluación de seguridad, privacidad y permisos.
- Trata las predicciones como hipótesis computacionales.

## Licencias y terminos

El skill local OpenFold3 declara:

```text
Apache-2.0 AND CC-BY-4.0
```

Los modelos, endpoints, contenedores, datos y servicios de NVIDIA/BioNeMo/NGC
pueden tener términos adicionales. Antes de uso comercial o redistribución,
revisa los términos oficiales de NVIDIA y de cada modelo/dataset.

## Limitaciones cientificas

Una estructura predicha, pose visualizada o métrica favorable no demuestra:

- función biológica;
- afinidad de unión;
- eficacia;
- toxicidad;
- seguridad;
- causalidad;
- utilidad clínica.

Los resultados computacionales deben tratarse como hipótesis que requieren
validación independiente y revisión científica humana.

## Nota sobre IA generativa

Este proyecto fue estructurado, documentado y extendido con asistencia de IA
generativa usando Codex basado en GPT-5, con nivel alto de razonamiento. La
responsabilidad de revisar, validar, auditar y usar el código de forma segura
permanece en la persona o equipo que lo ejecute.
