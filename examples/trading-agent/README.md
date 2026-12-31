# Trading agent example

This example uses a tiny static ONNX model with five normalized momentum
features and three output logits. The setup task is `classification`, with
labels `sell`, `hold`, and `buy`.

The model is intentionally small and interpretable. It demonstrates the
`zkml-trail` pipeline; it is not a trading strategy or a production model.

## Files

| File | Purpose |
|---|---|
| `model.onnx` | tiny Gemm model, length-5 input to 3 logits |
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
cd examples/trading-agent
./verify.sh
```

The script:

1. runs setup with a classification task and labels;
2. proves the sample input;
3. verifies the fresh receipt with the generated verifying key;
4. prints the inspection command.

On Windows, run the Bash script through Git Bash or WSL, or execute the
equivalent CLI commands manually.

## Honest scope

The proof demonstrates faithful execution of the fixed EZKL/Halo2 circuit
for a private input and public output. It does not prove that the input
represents real market data, that the decision is profitable, or that the
trading policy is appropriate.
