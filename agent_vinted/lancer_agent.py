"""Lancé par agent.bat : prépare Python la première fois, puis démarre l'agent."""
import os
import subprocess
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(CODE))

import lancer  # noqa: E402


def main():
    print("\n  ==========================================")
    print("              AGENT VINTED")
    print("  ==========================================")
    if sys.version_info < (3, 10):
        lancer.erreur("Ta version de Python est trop ancienne.\nInstalle Python 3.12 ou plus récent depuis python.org.")
    from vinted_auto.config import DONNEES
    dossier = DONNEES / "agent"         # son propre Python : ne touche pas à celui de Vinted Auto
    dossier.mkdir(exist_ok=True)
    exe = lancer.python_env(dossier)
    voulu = (Path(__file__).with_name("requirements.txt")).read_text(encoding="utf-8")
    marque = dossier / "python-env" / "outils.txt"
    if not marque.exists() or marque.read_text(encoding="utf-8") != voulu:
        lancer.titre("Installation des outils de l'agent (une seule fois, 1 à 2 minutes)...")
        r = subprocess.run([str(exe), "-m", "pip", "install", "--disable-pip-version-check", "-q", "-r",
                            str(Path(__file__).with_name("requirements.txt"))])
        if r.returncode != 0:
            lancer.erreur("L'installation a échoué. Vérifie ta connexion internet, puis relance agent.bat.")
        marque.write_text(voulu, encoding="utf-8")
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    r = subprocess.run([str(exe), "-m", "agent_vinted.serveur"], cwd=str(CODE), env=env)
    if r.returncode not in (0, 3221225786):     # 3221225786 = fenêtre fermée ou Ctrl+C sous Windows
        lancer.erreur("L'agent s'est arrêté (voir le message au-dessus).")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
