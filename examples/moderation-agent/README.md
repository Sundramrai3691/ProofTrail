# Moderation agent example

This example uses a tiny static ONNX classifier with eight content features
and one sigmoid output. The setup task is `binary`, with labels `allow` and
`remove`.

The model is intentionally small and interpretable. It demonstrates the
`prooftrail` pipeline; it is not a production moderation policy.

## Files

| File | Purpose |
|---|---|
| `model.onnx` | tiny Gemm + sigmoid model, length-8 input to 1 output |
| `sample_input.json` | example private input |
| `verify.sh` | setup, prove, and verify the example |

The example does not ship a pre-generated receipt or verifying key. The
`verify.sh` script generates them under this example's `.prooftrail` directory.

## Run

From the repository root:

```bash
python -m pip install -e ".[dev]"
python scripts/make_example_models.py
```

Then:

```bash
cd examples/moderation-agent
./verify.sh
```

The script runs setup, proves the sample input, and verifies the fresh receipt
with the generated verifying key.

On Windows, run the Bash script through Git Bash or WSL, or execute the
equivalent CLI commands manually.

## Honest scope

The proof demonstrates faithful execution of the fixed EZKL/Halo2 circuit
for a private input and public output. It does not prove that the content
features are accurate, that the moderation policy is fair, or that the
decision is correct.
