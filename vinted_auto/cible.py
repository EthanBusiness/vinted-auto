"""Où est l'article sur la photo 1 ? Pour que la photo 2 (le zoom) vise l'article et pas le milieu de l'image.

Gratuit : un petit modèle (U²-Net léger, 4,5 Mo, dans « modeles ») tourne sur le serveur, sans API. Il trouve le sujet principal, pas
« l'article » par son nom : c'est bon pour un objet posé, inutile pour un vêtement porté (le sujet serait la femme entière).
Lancé dans un programme à part (python -m vinted_auto.cible photo.jpg), pour rendre la mémoire dès que c'est fini et ne
jamais faire tomber le site. Au moindre doute : None, et le zoom reste au milieu comme avant."""
import subprocess
import sys
from pathlib import Path

MODELE = Path(__file__).resolve().parent / "modeles" / "u2netp.onnx"
COTE = 320                      # taille d'image attendue par le modèle
SURFACE_MIN, SURFACE_MAX = 0.02, 0.92      # en dehors : rien de net trouvé, ou l'article remplit déjà toute la photo


def viser(masque):
    """masque (COTE x COTE, de 0 à 1) -> (x, y) du sujet, de 0 à 1, ou None. L'article est demandé près du milieu de la
    photo 1 : à surface égale, ce qui est loin du milieu (un fauteuil au fond) compte donc moins."""
    import numpy as np
    surface = float((masque > 0.5).mean())
    if not SURFACE_MIN <= surface <= SURFACE_MAX:
        return None
    g = (np.arange(COTE) + 0.5) / COTE
    x, y = np.meshgrid(g, g)
    poids = np.where(masque > 0.5, masque, 0) * np.exp(-((x - 0.5) ** 2 + (y - 0.5) ** 2) / (2 * 0.35 ** 2))
    return float((poids * x).sum() / poids.sum()), float((poids * y).sum() / poids.sum())


def chercher(chemin):
    import numpy as np
    import onnxruntime as ort
    from PIL import Image
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    s = ort.InferenceSession(str(MODELE), options, providers=["CPUExecutionProvider"])
    with Image.open(chemin) as im:
        a = np.asarray(im.convert("RGB").resize((COTE, COTE)), dtype="float32")
    a = (a / max(float(a.max()), 1.0) - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
    return viser(s.run(None, {s.get_inputs()[0].name: a.transpose(2, 0, 1)[None].astype("float32")})[0][0, 0])


def trouver(chemin, delai: int = 40):
    """-> (x, y) de 0 à 1, ou None (rien trouvé, outil pas installé, trop long)."""
    try:
        r = subprocess.run([sys.executable, "-m", "vinted_auto.cible", str(chemin)], capture_output=True, text=True,
                           timeout=delai, cwd=str(Path(__file__).resolve().parent.parent))
        x, y = (float(v) for v in r.stdout.split())
        return (x, y) if 0 <= x <= 1 and 0 <= y <= 1 else None
    except Exception:  # noqa : jamais bloquant
        return None


if __name__ == "__main__":
    c = chercher(sys.argv[1])
    if c:
        print(f"{c[0]:.3f} {c[1]:.3f}")
