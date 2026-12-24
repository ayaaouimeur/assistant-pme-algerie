"""Recherche par le sens : modèle multilingual-e5-small, exécuté sur le processeur avec ONNX."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

import httpx
import numpy as np

REPO = "https://huggingface.co/intfloat/multilingual-e5-small/resolve/main/onnx"
FILES = {
    "model_qint8_avx512_vnni.onnx": "dd476dd0c2514e9b9be83aeb3853fac0763e0bdf4a71645407587d77c48a2d88",
    "tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
}
CACHE = Path(os.environ.get("PME_MODEL_DIR", Path.home() / ".cache" / "assistant-pme"))


def _fetch(name: str, digest: str) -> Path:
    """Télécharge le fichier une seule fois et vérifie son empreinte."""
    path = CACHE / name
    if path.exists():
        return path
    CACHE.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(f".{os.getpid()}.part")
    sha = hashlib.sha256()
    with httpx.stream("GET", f"{REPO}/{name}", follow_redirects=True, timeout=60) as response:
        response.raise_for_status()
        with partial.open("wb") as out:
            for block in response.iter_bytes(1 << 20):
                sha.update(block)
                out.write(block)
    if sha.hexdigest() != digest:
        partial.unlink()
        raise RuntimeError(f"Le fichier {name} téléchargé ne correspond pas à l'empreinte attendue.")
    partial.replace(path)
    return path


class Embedder:
    def __init__(self) -> None:
        import onnxruntime as ort
        from tokenizers import Tokenizer

        model, tokenizer = (_fetch(name, digest) for name, digest in FILES.items())
        self.tokenizer = Tokenizer.from_file(str(tokenizer))
        self.tokenizer.enable_truncation(512)
        self.tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        self.session = ort.InferenceSession(str(model), options, providers=["CPUExecutionProvider"])
        self.inputs = {i.name for i in self.session.get_inputs()}

    def __call__(self, texts: list[str], kind: str) -> np.ndarray:
        """kind vaut « query » ou « passage », comme l'attend le modèle e5."""
        vectors = []
        for start in range(0, len(texts), 16):
            batch = self.tokenizer.encode_batch([f"{kind}: {t}" for t in texts[start:start + 16]])
            ids = np.array([e.ids for e in batch], dtype=np.int64)
            mask = np.array([e.attention_mask for e in batch], dtype=np.int64)
            feed = {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
            hidden = self.session.run(None, {k: v for k, v in feed.items() if k in self.inputs})[0]
            mean = (hidden * mask[..., None]).sum(1) / mask.sum(1, keepdims=True)
            vectors.append(mean / np.linalg.norm(mean, axis=1, keepdims=True))
        return np.vstack(vectors)
