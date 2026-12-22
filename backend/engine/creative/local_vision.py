"""CLIP closed-set ranking. Scores are relative to these labels, not calibrated probabilities."""
from functools import lru_cache
import json
from pathlib import Path
from threading import Lock

from PIL import Image, ImageOps

ROOT = Path(__file__).parent / "models"
lock = Lock()


@lru_cache(maxsize=1)
def model():
    import numpy as np
    import onnxruntime as ort
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    session = ort.InferenceSession(str(ROOT / "vision_model_quantized.onnx"), options,
                                   providers=["CPUExecutionProvider"])
    return session, np.load(ROOT / "labels.npy"), json.loads((ROOT / "labels.json").read_text(encoding="utf8"))


def classify(path):
    try:
        import numpy as np
        with lock:
            session, vectors, labels = model()
        with Image.open(path) as im:
            rgb = ImageOps.fit(im.convert("RGB"), (224,224), method=Image.Resampling.BICUBIC)
        pixels = np.asarray(rgb, dtype=np.float32) / 255
        pixels = (pixels - [0.48145466,0.4578275,0.40821073]) / [0.26862954,0.26130258,0.27577711]
        inputs = pixels.transpose(2,0,1)[None].astype(np.float32)
        v = session.run(None, {"pixel_values":inputs})[0][0]
        sims = vectors @ (v / np.linalg.norm(v))
        first, second = sims.argsort()[-2:][::-1]
        score, margin = float(sims[first]), float(sims[first]-sims[second])
        label = labels[first]
        return dict(category=label, score=round(score,4), margin=round(margin,4),
                    confident=score >= .22 and margin >= .02 and label not in ("空白","其他"))
    except Exception:
        return None
