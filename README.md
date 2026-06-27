# BioNeMo PoC

Proof of concept para ejecutar modelos científicos de NVIDIA BioNeMo mediante
Python, NVIDIA-hosted NIM endpoints y Codex Agent Skills.

## Objetivo

Construir una base reproducible y segura para experimentar con modelos BioNeMo,
comenzando con predicción estructural de proteínas mediante OpenFold3.

Este repositorio es actualmente un entorno de investigación y validación
técnica. No es un sistema clínico ni un pipeline productivo de descubrimiento
de fármacos.

## Estado actual

La integración inicial está funcionando.

Se completaron los siguientes hitos:

- Proyecto creado en `/Users/alonsov/Projectos/bionemo-poc`.
- Entorno Conda utilizado: `salud_ai`.
- VS Code configurado para abrir el proyecto.
- Cliente Python `requests` instalado.
- API key de NVIDIA almacenada localmente en `.env`.
- Script de prueba OpenFold3 creado.
- Llamada al endpoint hospedado de NVIDIA ejecutada correctamente.
- Respuesta JSON y estructura PDB generadas.
- Codex CLI instalado.
- BioNeMo Agent Skill `openfold3-nim` instalado para Codex.
- Skill validado en `.agents/skills/openfold3-nim`.

## Componentes

### Runtime Python

El proyecto utiliza el entorno Conda:

```text
salud_ai
```

No se utiliza `.venv`.

### BioNeMo model

Modelo utilizado inicialmente:

```text
OpenFold3
```

Modalidad actual:

```text
NVIDIA-hosted NIM endpoint
```

### Codex Agent Skill

Skill instalado:

```text
.agents/skills/openfold3-nim/
```

El skill puede invocarse en Codex mediante:

```text
$openfold3-nim
```

## Estructura del proyecto

```text
bionemo-poc/
├── .agents/
│   └── skills/
│       └── openfold3-nim/
│           └── SKILL.md
├── artifacts/
│   └── openfold3-smoke-test/
│       ├── response.json
│       └── openfold3_structure_1.pdb
├── src/
│   └── openfold3_smoke.py
├── .env
├── .gitignore
├── AGENTS.md
└── README.md
```

El contenido exacto de `artifacts/` puede variar entre ejecuciones.

## Preparación del entorno

Abrir una terminal y ejecutar:

```bash
cd /Users/alonsov/Projectos/bionemo-poc
conda activate salud_ai
```

Comprobar el intérprete:

```bash
which python
python --version
```

Cargar las variables locales:

```bash
set -a
source .env
set +a
```

Comprobar la presencia de la clave sin mostrar su valor:

```bash
test -n "$NGC_API_KEY" \
  && echo "NGC_API_KEY disponible" \
  || echo "NGC_API_KEY ausente"
```

## Validación del script

Validar sintaxis:

```bash
python -m py_compile src/openfold3_smoke.py
```

Validar dependencia HTTP:

```bash
python -c "import requests; print(requests.__version__)"
```

## Ejecutar el smoke test

```bash
python src/openfold3_smoke.py
```

El script:

1. Obtiene `NGC_API_KEY` del entorno.
2. Construye un payload para OpenFold3.
3. Invoca el endpoint hospedado de NVIDIA.
4. Valida el estado HTTP.
5. Guarda la respuesta JSON original.
6. Extrae cada estructura retornada.
7. Guarda la estructura como PDB o CIF.
8. Reporta las métricas disponibles.

## Artefactos esperados

La prueba inicial genera artefactos bajo:

```text
artifacts/openfold3-smoke-test/
```

Archivos principales:

```text
response.json
openfold3_structure_1.pdb
```

`response.json` conserva la respuesta original del servicio.

El archivo PDB contiene la estructura retornada por OpenFold3.

## Secuencia del smoke test

La secuencia corta utilizada en la primera prueba es:

```text
MKTVRQERLKSIVR
```

Esta secuencia se utiliza únicamente para validar:

- autenticación;
- conectividad;
- estructura del payload;
- ejecución del endpoint;
- procesamiento de la respuesta;
- persistencia de artefactos.

El resultado no debe interpretarse como evidencia científica, diagnóstica,
terapéutica o clínica.

## Uso con Codex

Iniciar Codex desde la raíz del proyecto:

```bash
codex -C /Users/alonsov/Projectos/bionemo-poc
```

Dentro de Codex, listar skills:

```text
/skills
```

Invocar explícitamente OpenFold3:

```text
Usa $openfold3-nim.
```

Codex debe leer `AGENTS.md` y `README.md` antes de modificar o ejecutar el
proyecto.

## Seguridad

### Secretos

La API key se almacena únicamente en:

```text
.env
```

Reglas obligatorias:

- No incluir `.env` en Git.
- No imprimir el contenido de `.env`.
- No copiar la API key a código, documentación, prompts o logs.
- No guardar la API key en `response.json`.
- Validar su presencia únicamente mediante una prueba booleana.
- Rotar la clave si existe sospecha de exposición.

### Datos

No enviar al endpoint hospedado:

- datos personales;
- datos clínicos;
- PHI;
- datos genómicos identificables;
- secuencias propietarias;
- activos de investigación confidenciales;

sin una evaluación contractual, de privacidad, seguridad, residencia,
retención y transferencia internacional de datos.

## Reproducibilidad

Cada experimento futuro debería registrar:

- identificador del experimento;
- fecha y hora;
- modelo y versión;
- skill y versión;
- endpoint utilizado;
- secuencia o input;
- hash del input;
- parámetros;
- seed, cuando aplique;
- respuesta original;
- archivos PDB, CIF, SDF, FASTA, A3M o JSON;
- métricas de confianza;
- código de salida;
- duración;
- errores;
- interpretación científica humana.

## Criterios de finalización de una ejecución

Una ejecución se considera técnicamente completa cuando:

1. La solicitud HTTP termina correctamente.
2. La respuesta contiene JSON válido.
3. La estructura esperada de la respuesta es válida.
4. Se retorna al menos una estructura.
5. Los archivos de estructura no están vacíos.
6. La respuesta original queda preservada.
7. Las métricas disponibles quedan reportadas.
8. No se exponen secretos.
9. Las limitaciones científicas quedan documentadas.

## Roadmap

Próximos pasos previstos:

1. Ejecutar y validar OpenFold3 desde Codex.
2. Separar configuración, payload y lógica HTTP.
3. Añadir identificadores únicos por experimento.
4. Evitar sobrescritura accidental de resultados.
5. Registrar metadatos de reproducibilidad.
6. Añadir validaciones automáticas de PDB/CIF.
7. Probar una proteína pública con referencia estructural conocida.
8. Comparar resultados con una estructura experimental pública.
9. Evaluar Boltz-2 para una validación independiente.
10. Evaluar DiffDock para docking proteína-ligando.
11. Diseñar controles de seguridad y gobierno para datos sensibles.
12. Evaluar NIM local antes de utilizar información confidencial.

## Limitaciones actuales

- Es un proof of concept.
- Usa una secuencia corta de prueba.
- No existe todavía un conjunto de benchmarking.
- No se ha validado precisión científica.
- No se ha implementado control formal de costos.
- No se ha implementado observabilidad centralizada.
- No se ha implementado gestión empresarial de secretos.
- No se ha desplegado un NIM local.
- No se ha realizado validación clínica.
- Ningún resultado debe utilizarse para toma de decisiones clínicas.

## Principio científico

Una estructura predicha o una métrica favorable no demuestra por sí sola:

- función biológica;
- afinidad;
- eficacia;
- toxicidad;
- seguridad;
- causalidad;
- utilidad clínica.

Los resultados computacionales deben tratarse como hipótesis que requieren
validación independiente y revisión científica humana.