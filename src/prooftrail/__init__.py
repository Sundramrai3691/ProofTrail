"""ProofTrail-Verifiable-AI-Decisions: cryptographic receipts for AI agent decisions.

prooftrail turns a single AI agent inference into a tamper-evident,
independently verifiable receipt backed by a zero-knowledge proof
(Halo2 via EZKL). A receipt proves that a *specific* model ran on a
*real* (private) input and produced *this* output, without revealing the
input or the model weights.

Public API:
    from prooftrail import setup_model, prove, verify, inspect_receipt
"""

from .version import __version__, RECEIPT_VERSION, PROVING_SYSTEM
from .backend import setup_model, prove, verify
from .receipt import build_receipt, inspect_receipt
from .errors import ProofTrailError, CircuitCompilationError, ModelNotSetupError

__all__ = [
    "__version__",
    "RECEIPT_VERSION",
    "PROVING_SYSTEM",
    "setup_model",
    "prove",
    "verify",
    "build_receipt",
    "inspect_receipt",
    "ProofTrailError",
    "CircuitCompilationError",
    "ModelNotSetupError",
]
