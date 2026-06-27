# Codex instructions for BioNeMo PoC

## Required startup behavior

Before performing any task:

1. Confirm that the repository root is:
   `/Users/alonsov/Projectos/bionemo-poc`.
2. Read `README.md`.
3. Inspect relevant existing files before proposing changes.
4. Confirm the Python interpreter before running Python.
5. Never read or display the contents of `.env`.

## Project purpose

This repository is a proof of concept for using NVIDIA BioNeMo scientific
models through hosted NIM endpoints, Python, and Codex Agent Skills.

The current model is OpenFold3.

This is an experimental research repository. It is not a clinical system and
its outputs must not be treated as diagnostic, therapeutic, or clinically
validated results.

## Python environment

The existing Conda environment is:

```text
salud_ai
```

Do not create a `.venv`.

Do not install packages in the Conda base environment.

When the current shell already has `salud_ai` activated, use:

```bash
python
```

When explicit environment selection is required, use:

```bash
conda run -n salud_ai python
```

Before executing Python, verify:

```bash
which python
python --version
```

## Existing implementation

Primary script:

```text
src/openfold3_smoke.py
```

Syntax validation:

```bash
python -m py_compile src/openfold3_smoke.py
```

Current execution command:

```bash
python src/openfold3_smoke.py
```

Existing output directory:

```text
artifacts/openfold3-smoke-test/
```

Expected output types include:

```text
response.json
*.pdb
*.cif
```

## BioNeMo skill

The OpenFold3 skill is installed at:

```text
.agents/skills/openfold3-nim/
```

Use the following skill for OpenFold3 tasks:

```text
$openfold3-nim
```

Inspect its `SKILL.md` before changing OpenFold3 request or response handling.

Use the NVIDIA-hosted endpoint unless the user explicitly requests a local NIM
deployment.

## Secrets

The project may expose `NGC_API_KEY` to the process environment.

Mandatory rules:

- Never display the API key.
- Never print `.env`.
- Never open `.env` unless explicitly authorized by the user.
- Never embed credentials in Python, Markdown, JSON, shell scripts, logs, or
  prompts.
- Never commit `.env`.
- Never copy environment values into artifacts.
- Check secret presence only through a boolean test.

Allowed check:

```bash
test -n "$NGC_API_KEY" \
  && echo "NGC_API_KEY available" \
  || echo "NGC_API_KEY missing"
```

Forbidden examples:

```bash
cat .env
echo "$NGC_API_KEY"
env
printenv
```

Do not run broad environment-dumping commands.

## Network policy

Explain the planned external call before executing it.

Request user approval before:

- making a new network call;
- invoking a new NVIDIA endpoint;
- downloading a package;
- cloning a repository;
- installing a dependency;
- downloading a model or container;
- transmitting a new biological sequence.

Do not transmit personal, clinical, proprietary, confidential, or identifiable
genomic information without explicit authorization and a prior security and
privacy assessment.

## Change policy

Before changing code:

1. Inspect the current implementation.
2. Describe the proposed change.
3. Identify files that will be modified.
4. Preserve backward compatibility unless otherwise requested.
5. Prefer small, reviewable changes.

After changing Python:

1. Run syntax validation.
2. Run relevant local tests.
3. Report files changed.
4. Report commands executed.
5. Report unresolved risks or assumptions.

Do not overwrite existing scientific artifacts without explicit approval.

New executions should use a new experiment directory or a unique execution ID.

## Scientific artifact policy

Preserve:

- raw API responses;
- input sequences;
- request parameters;
- model metadata when available;
- PDB/CIF files;
- metrics;
- timestamps;
- validation results;
- error responses.

Never preserve only an agent-generated narrative while discarding the raw
scientific result.

Do not silently modify returned PDB, CIF, FASTA, A3M, SDF, SMILES, or JSON
content.

## Scientific interpretation

The initial sequence:

```text
MKTVRQERLKSIVR
```

is an API smoke test only.

Do not infer biological relevance from this test.

A prediction must not be presented as proof of:

- biological function;
- binding affinity;
- efficacy;
- toxicity;
- safety;
- clinical utility.

Clearly distinguish:

- observed model output;
- technical validation;
- scientific inference;
- hypothesis;
- independently validated evidence.

## Completion criteria

An OpenFold3 execution is complete only when:

1. The request succeeds or its failure is explicitly reported.
2. The HTTP status is captured.
3. The response is valid JSON.
4. The response schema is validated.
5. At least one non-empty PDB or CIF is produced.
6. The raw response is preserved.
7. Available confidence metrics are reported.
8. No secrets are exposed.
9. Scientific limitations are stated.
10. All modified and generated files are listed.

## Current next objective

The next objective is to execute the existing OpenFold3 smoke test through
Codex using `$openfold3-nim`, without modifying the existing payload.

After that succeeds, propose a refactoring for reproducible experiments,
including:

- unique experiment identifiers;
- non-destructive output directories;
- request metadata;
- execution metadata;
- checksums;
- structured error handling;
- input configuration separate from source code.

Do not implement that refactoring until the user approves the proposed design.