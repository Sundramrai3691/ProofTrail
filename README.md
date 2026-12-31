# ProofTrail-Verifiable-AI-Decisions

I built **ProofTrail-Verifiable-AI-Decisions** (`prooftrail`) as a Python project for issuing cryptographic receipts
for ONNX AI agent decisions. It compiles a model into an EZKL/Halo2 zero-knowledge
circuit, runs private inference, produces a proof that the circuit executed
on a private input and produced a public output, and packages the proof,
public values, and decision metadata into a JSON receipt.

The project is designed for audit trails where a verifier should be able to
check the proof without receiving the private input or model weights.

## Overview

The current implementation provides three ways to use the same backend:

- a `prooftrail` CLI for setup, proving, verification, inspection, agent
  listing, and serving the API;
- a Python API (`setup_model`, `prove`, `verify`, `build_receipt`, and
  `inspect_receipt`);
- a FastAPI service for model registration, decision proving, receipt
  verification, public-key/SRS download, receipt lookup, and history.

A model is registered once per model version. Setup copies the ONNX model
into a local bundle, compiles it into a fixed Halo2 circuit, creates a
proving key and verifying key, and stores circuit settings and the public
SRS. Each decision then runs the model privately, generates a witness and
proof in an isolated subprocess, and writes a receipt.

The proof statement is approximately:

> There exists a private input `x` whose in-circuit Poseidon hash is `H`,
> such that the fixed circuit committed by the verifying key produces public
> output `O`.

The input and model weights remain private. The input hash and output are
public values in the proof.

## Problem statement and motivation

An ordinary application log usually records a decision, but it does not
mathematically demonstrate which model executed or which input was used.
Signing a decision can protect it from alteration, but a signature does not
prove that the claimed model actually ran.

`prooftrail` addresses a narrower problem: faithful execution of a fixed
ONNX model in a zero-knowledge proof. It is useful when a decision audit trail
needs to demonstrate execution against a specific circuit and to keep the
input and model weights private.

The project does not prove that the input was truthful, that the model was
fair or appropriate, that the decision was ethical, or that the caller had
authorization. Those properties require separate evidence and controls.

## Key features

- Static ONNX model compilation through EZKL into a Halo2 circuit.
- One-time setup per model version with a proving key, public verifying key,
  circuit settings, copied ONNX model, and SRS.
- In-circuit hashed input visibility using Poseidon.
- Public output visibility and fixed model parameter visibility.
- Per-decision proof generation in an isolated subprocess.
- Timeout and retry handling for native EZKL prover stalls.
- JSON receipts with public decision metadata and embedded proof/settings.
- Independent verification against a verifying key and SRS.
- Cross-checks between proof public values and receipt output/input hash.
- CLI, Python package API, and FastAPI service.
- Flexible numeric input parsing for flat lists, known JSON keys, and nested
  JSON numeric leaves.
- Setup-time task configuration for classification, binary, score, or raw
  output decoding.
- Local artifact store with per-agent metadata, index, receipts, and history.
- Docker image and Compose service with persistent `/data` storage.
- Example ONNX agents for trading, moderation, and hiring scoring.

## Architecture overview

The project separates orchestration from the EZKL/Halo2 backend:

- `cli.py` parses commands and presents human-readable output.
- `api.py` exposes the FastAPI routes and calls the same backend functions.
- `backend.py` performs ONNX inspection, setup, proof generation, verification,
  and public-value decoding.
- `_prove_worker.py` runs witness generation and proof creation in a separate
  Python process.
- `store.py` manages the local artifact store, model index, metadata,
  receipts, and history.
- `receipt.py` assembles receipt JSON, decodes raw outputs into labels/scores,
  and renders inspection text.
- `inputs.py` converts JSON input shapes into a flat numeric feature vector.
- `errors.py` defines teaching-oriented errors and hints.
- `version.py` owns package, receipt schema, and proving-system version strings.

The local store defaults to `./.prooftrail` and can be moved with
`PROOFTRAIL_HOME`.

```mermaid
flowchart LR
    U[User or agent application] --> CLI[prooftrail CLI]
    U --> API[FastAPI service]
    CLI --> B[backend.py]
    API --> B

    B --> ONNX[ONNX model]
    B --> STORE[Store]
    STORE --> META[agent metadata and index]
    STORE --> BUNDLE[agent bundle]

    subgraph Setup
        ONNX --> SETTINGS[EZKL settings]
        SETTINGS --> CAL[calibration]
        CAL --> COMPILE[compiled Halo2 circuit]
        COMPILE --> PK[proving key]
        COMPILE --> VK[verifying key]
        SRS[SRS] --> PK
        SRS --> VK
    end

    subgraph Prove
        INPUT[private decision input] --> WITNESS[witness generation]
        COMPILE --> WITNESS
        PK --> WITNESS
        SRS --> WITNESS
        WITNESS --> PROOF[EZKL proof]
        PROOF --> RECEIPT[JSON receipt]
        SETTINGS --> RECEIPT
        VK --> RECEIPT
    end

    subgraph Verify
        RECEIPT --> VERIFY[backend.verify]
        VK2[public verifying key] --> VERIFY
        SRS2[public SRS] --> VERIFY
        SETTINGS2[embedded settings] --> VERIFY
        VERIFY --> RESULT[verified / not verified]
    end

    BUNDLE --> PK
    BUNDLE --> VK
    BUNDLE --> SRS
    BUNDLE --> SETTINGS
    BUNDLE --> COMPILE
```

The diagram shows the actual storage and execution boundaries. In normal
setup, the proving key is kept in the local bundle, while the verifying key
and SRS are public parameters. A receipt embeds the proof object and settings;
verification still needs the matching public verifying key and SRS.

## How the system works

### 1. Setup

`setup_model` or `prooftrail setup`:

1. hashes the ONNX file;
2. derives an agent ID from the supplied name and model hash;
3. copies the ONNX model into the agent bundle;
4. inspects the first free ONNX graph input and determines its flattened length;
5. creates EZKL run arguments with:
   - `input_visibility = "hashed"`;
   - `output_visibility = "public"`;
   - `param_visibility = "fixed"`;
6. generates circuit settings;
7. calibrates settings using a representative input or a generated fallback
   vector;
8. compiles the ONNX graph into a circuit;
9. obtains or generates the SRS;
10. creates the proving key and verifying key;
11. stores metadata and registers the model hash/name/agent ID.

The model hash is SHA-256 of the ONNX file. The agent ID is a short hash of
the supplied name and model hash.

### 2. Proving

`prove` or `prooftrail prove`:

1. resolves the registered agent. The CLI resolves it by model hash.
2. validates the flattened input length against the setup-time input length.
3. writes an EZKL-format input file to a temporary directory.
4. starts `_prove_worker.py` in a fresh subprocess.
5. runs `ezkl.gen_witness` and `ezkl.prove`.
6. reads the proof object from a temporary proof file.
7. decodes the public output and Poseidon input hash from the proof.
8. returns a `ProveResult`.

The input temporary file is removed when the proving directory is cleaned up.
The input is not written to the artifact store by the backend.

The proof subprocess has a 90-second timeout and up to four attempts.
Timeouts retry in a fresh process. A real non-panic process error stops
earlier rather than retrying indefinitely.

### 3. Receipt construction

`build_receipt` adds:

- receipt ID and issuance timestamp;
- agent ID and model hash;
- redacted input marker and Poseidon input hash;
- raw output, decoded decision, and confidence;
- proof preview and proving-system metadata;
- verifying-key hash, SRS hash, and logrows;
- embedded proof object and settings;
- human-facing guarantee/limitation fields;
- a public statement.

The full proof object and settings are stored in `_prooftrail_verification`.
This makes the receipt self-contained for proof data, while the matching
verifying key and SRS remain separate public parameters.

### 4. Verification

`verify`:

1. loads `_prooftrail_verification` from the receipt;
2. checks that the supplied verifying key hashes to the receipt's `vk_hash`;
3. locates the SRS from an explicit path, beside the verifying key, or the
   local SRS cache;
4. checks that the SRS hashes to the receipt's `srs_hash`;
5. runs `ezkl.verify` with proof, settings, verifying key, and SRS;
6. decodes the proof output and input hash;
7. compares the proof output to the receipt's stated output;
8. compares the proof input hash to the receipt's stated input hash.

The verifier does not receive the model or private input.

## End-to-end workflow

```text
ONNX model
    -> setup / compile
    -> fixed Halo2 circuit + proving key + verifying key + SRS

private input
    -> parse / flatten
    -> witness generation
    -> proof generation
    -> public output + Poseidon input hash

proof + settings + public values
    -> JSON receipt

receipt + public verifying key + public SRS
    -> independent verification
```

The normal CLI flow is:

```bash
prooftrail setup model.onnx --name "my-agent" \
  --task classification --labels "sell,hold,buy" \
  --calibration sample_input.json

prooftrail prove --model model.onnx --input decision_input.json \
  --output receipt.json

prooftrail verify receipt.json --vk .prooftrail/agents/<agent_id>/vk.key

prooftrail inspect receipt.json
```

The setup output prints the agent ID and artifact paths. The verifying key
and SRS are public parameters. The proving key is private local material.

## Technology stack

- Python 3.9 or newer
- EZKL 22.x–23.x
- Halo2 through EZKL
- ONNX
- NumPy
- Click
- FastAPI
- Uvicorn
- Pydantic 2
- python-multipart
- pytest and HTTPX for development/tests
- Docker and Docker Compose
- GitHub Actions CI

The package metadata requires Python `>=3.9`. The current CI workflow tests
with Python 3.11.

## Repository structure

```text
.
├── src/prooftrail/
│   ├── __init__.py              # package-level public API
│   ├── _prove_worker.py         # isolated witness/proof subprocess
│   ├── api.py                   # FastAPI routes
│   ├── backend.py               # setup, prove, verify, EZKL integration
│   ├── cli.py                   # Click CLI
│   ├── errors.py                # error types and teaching hints
│   ├── inputs.py                # flexible JSON input parsing
│   ├── receipt.py               # receipt assembly and inspection
│   ├── store.py                 # artifact store and metadata
│   └── version.py               # version constants
├── tests/
│   ├── test_end_to_end.py       # real EZKL setup/prove/verify test
│   └── test_inputs_and_decode.py
├── examples/
│   ├── trading-agent/
│   ├── moderation-agent/
│   └── hiring-agent/
├── scripts/make_example_models.py
├── .github/workflows/ci.yml
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml
└── LICENSE
```

## Installation and setup

### Local Python environment

Use Python 3.11 for the closest match to the CI workflow:

```bash
python -m venv .venv
```

Activate it:

```powershell
.venv\Scripts\Activate.ps1
```

or:

```bash
source .venv/bin/activate
```

Install the package in editable mode:

```bash
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

The `dev` extra adds pytest and HTTPX.

### Docker

```bash
docker compose up --build
```

The Compose service:

- exposes port 8000;
- mounts a named volume at `/data`;
- sets `PROOFTRAIL_HOME=/data`;
- sets `RAYON_NUM_THREADS=4`;
- runs `prooftrail serve --host 0.0.0.0 --port 8000`.

Open `http://localhost:8000/docs` for interactive API documentation.

## Environment configuration

The only application environment variable read by the source is:

```text
PROOFTRAIL_HOME
```

It sets the root of the local artifact store. The default is
`./.prooftrail`.

```bash
export PROOFTRAIL_HOME=/absolute/path/to/prooftrail-data
```

PowerShell:

```powershell
$env:PROOFTRAIL_HOME = "C:\path\to\prooftrail-data"
```

Docker Compose sets `PROOFTRAIL_HOME=/data`.

The Dockerfile/Compose configuration also sets `RAYON_NUM_THREADS=4` for
bounded native thread usage in constrained containers.

## Running the application

### CLI

```bash
prooftrail --help
prooftrail setup --help
prooftrail prove --help
prooftrail verify --help
```

The CLI commands are:

- `setup`
- `prove`
- `verify`
- `inspect`
- `agents`
- `serve`

### FastAPI service

```bash
prooftrail serve --host 0.0.0.0 --port 8000
```

or:

```bash
docker compose up
```

## Usage examples

### Setup with a representative calibration input

```bash
prooftrail setup model.onnx --name "my-agent" \
  --task classification \
  --labels "sell,hold,buy" \
  --calibration representative_input.json
```

The calibration input is a JSON file accepted by `load_input_file`. It should
represent the range and shape of inputs the model will receive.

### Prove a decision

```bash
prooftrail prove \
  --model model.onnx \
  --input decision_input.json \
  --output receipt.json
```

The input JSON can be:

```json
[0.82, 0.61, 0.44, 0.50, 0.33]
```

or:

```json
{
  "input": [0.82, 0.61, 0.44, 0.50, 0.33]
}
```

Known keys include `input_data`, `input`, `features`, `values`, `x`, and
`data`. Nested JSON without a known key falls back to flattening numeric
leaves in declaration order.

### Verify

```bash
prooftrail verify receipt.json --vk .prooftrail/agents/<agent_id>/vk.key
```

If the SRS is not beside the verifying key and not in the local cache, pass:

```bash
prooftrail verify receipt.json --vk vk.key --srs kzg.srs
```

### Inspect

```bash
prooftrail inspect receipt.json
```

### Python API

```python
from prooftrail import setup_model, prove, verify, build_receipt
from prooftrail.store import Store

store = Store()
setup = setup_model(
    "model.onnx",
    "my-agent",
    task="classification",
    labels=["sell", "hold", "buy"],
    calibration_input=[0.82, 0.61, 0.44, 0.50, 0.33],
    store=store,
)

result = prove("model.onnx", [0.82, 0.61, 0.44, 0.50, 0.33], store=store)
receipt = build_receipt(result)
verification = verify(receipt, store.bundle_dir(setup.meta.agent_id) / "vk.key", store=store)

print(verification.verified)
```

## API documentation

Run `prooftrail serve` or Docker Compose, then open
`http://localhost:8000/docs`.

| Method and path | Purpose |
|---|---|
| `GET /` | Service metadata and endpoint list |
| `GET /health` | Health check |
| `POST /agents/register` | Upload ONNX model and run setup |
| `POST /agents/{agent_id}/decide` | Parse input, prove, issue receipt |
| `POST /receipts/verify` | Verify a receipt; optional inline `vk_key` |
| `GET /receipts/{receipt_id}` | Retrieve a stored receipt |
| `GET /agents/{agent_id}/vk` | Download verifying key |
| `GET /agents/{agent_id}/srs` | Download SRS |
| `GET /agents/{agent_id}/history` | Stored receipt history with input redacted |

### Register

```bash
curl -F "model=@model.onnx" \
  -F "name=my-agent" \
  -F "task=classification" \
  -F "labels=sell,hold,buy" \
  http://localhost:8000/agents/register
```

The API registration route does not accept a calibration input. It uses
`setup_model`'s default calibration behavior.

### Decide

```bash
curl -X POST "http://localhost:8000/agents/<agent_id>/decide" \
  -H "content-type: application/json" \
  -d '{"decision_input":{"input":[0.82,0.61,0.44,0.50,0.33]}}'
```

The API returns the receipt ID, decision output, performance values, and full
receipt.

### Verify

```bash
curl -X POST http://localhost:8000/receipts/verify \
  -H "content-type: application/json" \
  -d '{"receipt": <receipt-object>, "vk_key": "<vk-key-contents>"}'
```

`vk_key` is optional. When omitted, the server resolves the verifying key from
the local store for the receipt's agent ID.

## Testing instructions

Install development dependencies:

```bash
python -m pip install -e ".[dev]"
```

Run all tests:

```bash
python -m pytest -q
```

The test suite contains:

- fast input parsing and decision-decoding tests;
- a real EZKL/Halo2 end-to-end setup/prove/verify test;
- a wrong-verifying-key rejection test;
- a tampered receipt rejection test.

The end-to-end test creates a tiny ONNX model and runs the real circuit
pipeline. It is slower and requires EZKL/ONNX to be installed.

Run the example pipeline:

```bash
python scripts/make_example_models.py
```

Then, from the repository root:

```bash
examples/trading-agent/verify.sh
examples/moderation-agent/verify.sh
examples/hiring-agent/verify.sh
```

The scripts are Bash scripts. On Windows, run them through Git Bash or WSL,
or execute the equivalent CLI commands manually.

## Technical implementation details

### Visibility configuration

Setup sets EZKL run arguments to:

```text
input_visibility  = "hashed"
output_visibility = "public"
param_visibility  = "fixed"
```

`hashed` input visibility means the private input is committed through an
in-circuit Poseidon hash exposed as a public value. `public` output visibility
reveals the output. `fixed` parameter visibility bakes model weights into the
circuit/verifying key.

### Input parsing

`parse_input` accepts:

- a number;
- a flat list;
- a dict with a known key;
- nested JSON numeric leaves.

Booleans become `1.0` or `0.0`. Strings and `None` are skipped. A dict without
a known key uses numeric leaves in declaration order.

### Decision decoding

The raw output is always the cryptographic public value. Setup-time task
configuration only turns it into a human-facing decision:

- `classification`: softmax when needed, then argmax;
- `binary`: threshold the first output;
- `score`: use the first output as a score string;
- `raw`: return `"raw"` without confidence.

The receipt's `decision` and `confidence` fields are presentational. They are
not separately bound by the proof.

### Artifact store

The default store layout is:

```text
.prooftrail/
├── index.json
├── agents/
│   └── <agent_id>/
│       ├── meta.json
│       ├── model.onnx
│       ├── settings.json
│       ├── model.compiled
│       ├── pk.key
│       ├── vk.key
│       ├── kzg.srs
│       └── history.json
├── receipts/
│   └── <receipt_id>.json
└── srs/
    └── kzg_<logrows>.srs
```

The proving key is private local material. The verifying key, settings, SRS,
and receipt proof data are public or shareable.

## Security considerations

### What the proof supports

The proof supports a statement about faithful execution of the fixed circuit:
the private input had the public Poseidon hash, and the circuit produced the
public output.

The verifier checks:

- the proof against settings, verifying key, and SRS;
- verifying-key hash against the receipt;
- SRS hash against the receipt;
- receipt output against proof output;
- receipt input hash against proof input hash.

### What is not proven

The project does not prove:

- input accuracy or honesty;
- real-world provenance of the input;
- model fairness, bias, or appropriateness;
- decision correctness or ethics;
- human non-intervention;
- caller authorization;
- timestamp accuracy;
- that the model hash in a receipt is independently bound to the verifying key.

The current receipt schema includes human-facing guarantee fields such as
`human_did_not_override`, `input_was_valid`, and `correct_model_version`.
These fields are issuer-created presentation values. The current verifier
does not independently validate all of those claims. Treat them as
human-readable statements, not as additional cryptographic guarantees.

The receipt's `attestation.verified` field is set when the receipt is
constructed. It is not a substitute for running `prooftrail verify`.

### Model hash limitation

The normal CLI flow resolves a registered agent by the hash of the supplied
ONNX file. The API decision route uses the bundle's copied ONNX model.

The current verifier does not cryptographically connect the receipt's
`agent.model_hash` to the verifying key. A verifier should separately pin and
publish the expected model hash/verifying-key hash out of band when model
version identity matters.

### SRS trust

EZKL/Halo2 KZG verification uses a structured reference string. Setup prefers
the canonical perpetual-powers-of-tau SRS via `ezkl.get_srs`. If that host
cannot be reached, setup falls back to `ezkl.gen_srs` locally.

A locally generated SRS is effectively a trusted setup by the issuer. A
party that knew the generation toxic waste could forge proofs. For
adversarial use, distribute the canonical ceremony SRS and verify its hash
out of band.

### API security

The FastAPI service currently has no authentication, authorization, TLS
termination, or per-user access control. Run it behind a trusted reverse proxy
with authentication/TLS for exposed deployments. The server also accepts
uploaded ONNX models and runs native proof setup/proving workloads, so it
should not be exposed to untrusted users without resource controls.

The proving key is kept in the server's local store. Do not expose
`PROOFTRAIL_HOME` or the proving key through the API.

### Input privacy

The input is passed to the prover as a temporary JSON file. The CLI/API
backend does not persist the input in the artifact store. Network privacy
still requires HTTPS/TLS or another transport protection.

## Current limitations

- The ONNX graph must have static shapes. Dynamic batch/sequence dimensions
  are not supported by the fixed circuit.
- EZKL must support every operator used by the model.
- Calibration is important. A degenerate or unrepresentative input can
  produce poor scales/lookup tables or unstable proof behavior.
- Proof generation is slower and more resource-intensive than ordinary
  inference.
- The proof demonstrates quantized EZKL fixed-point execution, not exact
  floating-point model behavior.
- The current receipt timestamp is issuance time, not a proof-enforced
  timestamp.
- The current verifier does not bind `agent.model_hash` to the verifying key.
- The current receipt schema includes issuer-created guarantee fields that
  are stronger than what the verifier independently checks.
- `attestation.verified` is issuer-created and should not replace an explicit
  verification command.
- The API has no authentication or authorization.
- API registration uses default calibration behavior because the route does
  not accept a calibration input.
- The proof worker timeout/retry behavior is a stall mitigation, not a
  guarantee that every model will prove within the configured limit.
- A local-generated SRS has a trusted-setup weakness.
- The project does not include a production key-management or revocation
  system.

## Future improvements

Possible future work, without changing the current implementation:

- bind model hash to the verifying key or publish a signed model registry;
- make receipt guarantee fields explicit about issuer-created vs proof-enforced
  claims;
- add authenticated API access and per-agent authorization;
- add a verification-time timestamp or external timestamp authority;
- support calibration input through the API registration route;
- add configurable proof timeout/retry settings;
- add key rotation and revocation metadata;
- add a canonical-SRS distribution/verification workflow;
- support a broader set of ONNX operators as EZKL support expands;
- add optional external storage/backends for receipts and agent bundles.

## Licence and acknowledgements

`prooftrail` is licensed under the MIT License. See [LICENSE](LICENSE).

The existing MIT copyright notice is preserved.

The project uses [EZKL](https://github.com/zkonduit/ezkl) and Halo2 for
circuit compilation and zero-knowledge proof generation. ONNX is used for
model interchange.
