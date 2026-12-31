# Hiring agent example

This example uses a tiny static ONNX scorer with six resume features and one
ReLU-bounded output. The setup task is `score`.

The model is intentionally small and interpretable. It demonstrates the
`zkml-trail` pipeline; it is not a production hiring system or evidence of
fairness.

## Files

| File | Purpose |
|---|---|
| `model.onnx` | tiny Gemm + ReLU model, length-6 input to 1 score |
| `sample_input.json` | example private input |
| `verify.sh` | setup, prove, and verify the example |

The example does not ship a pre-generated receipt or verifying key. The
`verify.sh` script generates them under this example's `.zkml-trail` directory.

## Run

From the repository root:

```bash
python -m pip install -e ".[dev]"
python scripts/make_example_models.py
```

Then:

```bash
cd examples/hiring-agent
./verify.sh
```

The script runs setup, proves the sample input, and verifies the fresh receipt
with the generated verifying key.

On Windows, run the Bash script through Git Bash or WSL, or execute the
equivalent CLI commands manually.

## Honest scope

The proof demonstrates faithful execution of the fixed EZKL/Halo2 circuit
for a private input and public output. It does not prove that the resume
features are accurate, that the score is appropriate, or that the model is
fair.
