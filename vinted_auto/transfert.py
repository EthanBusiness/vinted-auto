"""Déménager les données (base, images, clés) d'un PC vers le site en ligne, ou en faire une sauvegarde.

Export : un ZIP avec base.sqlite (copie propre, même pendant que le site tourne), les images
(sauf le cache Shein, qui se retélécharge tout seul) et le fichier .env (les clés : à ne partager avec personne).
Import : le ZIP est mis de côté, puis le site redémarre et l'installe avant d'ouvrir la base.
"""
import os
import shutil
import sqlite3
import tempfile
import time
import zipfile
from pathlib import Path

from .config import DONNEES, FICHIER_ENV, IMAGES

BASE = DONNEES / "base.sqlite"
EN_ATTENTE = DONNEES / "import-en-attente.zip"
MAX_IMPORT = 4 * 1024 * 1024 * 1024


def volume_manquant() -> bool:
    """Chez Railway, sans volume, les données seraient écrites dans le conteneur : perdues à chaque mise à jour."""
    if not os.environ.get("RAILWAY_ENVIRONMENT"):
        return False
    point = os.environ.get("RAILWAY_VOLUME_MOUNT_PATH") or ""
    return not point or Path(point).resolve() != DONNEES.resolve()


def nettoyer_restes():
    """Envois ratés et import pas encore installé : place libérée avant un nouvel import."""
    for f in (EN_ATTENTE, EN_ATTENTE.with_suffix(".partiel")):
        if f.exists():
            f.unlink()


def place_libre() -> int:
    return shutil.disk_usage(DONNEES).free


def mo(n: int) -> str:
    return f"{n / 1024 / 1024:,.0f} Mo".replace(",", " ")


def exporter() -> Path:
    """Écrit le ZIP dans un fichier temporaire et renvoie son chemin (à supprimer après envoi)."""
    tmp = Path(tempfile.mkdtemp(prefix="vinted-auto-export-"))
    copie = tmp / "base.sqlite"
    src = sqlite3.connect(BASE)
    dst = sqlite3.connect(copie)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    sortie = tmp / "donnees.zip"
    with zipfile.ZipFile(sortie, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as z:
        z.write(copie, "base.sqlite")
        if FICHIER_ENV.exists():
            z.write(FICHIER_ENV, ".env")
        for f in sorted(IMAGES.rglob("*")):
            rel = f.relative_to(IMAGES)
            if f.is_file() and rel.parts[0] != "shein":
                z.write(f, "images/" + rel.as_posix(), compress_type=zipfile.ZIP_STORED)
    copie.unlink()
    return sortie


def verifier(chemin: Path):
    try:
        with zipfile.ZipFile(chemin) as z:
            noms = z.namelist()
    except zipfile.BadZipFile:
        raise ValueError("Ce fichier n'est pas un export de Vinted Auto (ZIP illisible).")
    if "base.sqlite" not in noms:
        raise ValueError("Ce fichier n'est pas un export de Vinted Auto (pas de base.sqlite dedans).")
    for n in noms:
        if n.startswith("/") or ".." in Path(n).parts or not (n in ("base.sqlite", ".env") or n.startswith("images/")):
            raise ValueError(f"Fichier inattendu dans l'export : {n}")


def appliquer_si_en_attente() -> bool:
    """Au démarrage, avant d'ouvrir la base : installe l'export reçu. L'ancienne base est gardée à côté."""
    if not EN_ATTENTE.exists():
        return False
    try:
        verifier(EN_ATTENTE)
    except ValueError:
        EN_ATTENTE.rename(DONNEES / f"import-refuse-{int(time.time())}.zip")
        return False
    sessions = []
    if BASE.exists():
        shutil.copy2(BASE, DONNEES / f"base-avant-import-{time.strftime('%Y%m%d-%H%M%S')}.sqlite")
        try:      # les personnes connectées au site le restent après l'import
            c = sqlite3.connect(BASE)
            sessions = c.execute("SELECT jeton, role, quand FROM sessions").fetchall()
            c.close()
        except sqlite3.Error:
            pass
    for suffixe in ("-wal", "-shm"):
        p = BASE.with_name(BASE.name + suffixe)
        if p.exists():
            p.unlink()
    with zipfile.ZipFile(EN_ATTENTE) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            if info.filename == "base.sqlite":
                cible = BASE
            elif info.filename == ".env":
                cible = DONNEES / ".env.importe"
            else:
                cible = IMAGES / info.filename[len("images/"):]
            cible.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, open(cible, "wb") as dst:
                shutil.copyfileobj(src, dst, 1024 * 1024)
    if sessions:
        c = sqlite3.connect(BASE)
        try:
            c.execute("CREATE TABLE IF NOT EXISTS sessions (jeton TEXT PRIMARY KEY, role TEXT, quand REAL)")
            c.executemany("INSERT OR IGNORE INTO sessions(jeton, role, quand) VALUES (?, ?, ?)", sessions)
            c.commit()
        finally:
            c.close()
    _fusionner_env(DONNEES / ".env.importe")
    EN_ATTENTE.unlink()
    return True


def _fusionner_env(importe: Path):
    """Les clés de l'ancien PC complètent celles du site (une clé déjà réglée ici est gardée)."""
    from . import config
    if not importe.exists():
        return
    anciennes = {}
    for ligne in importe.read_text(encoding="utf-8-sig").splitlines():
        ligne = ligne.strip()
        if ligne and not ligne.startswith("#") and "=" in ligne:
            k, v = ligne.split("=", 1)
            v = v.strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
                v = v[1:-1]
            anciennes[k.strip()] = v
    actuelles = config.lire_env()
    config.enregistrer_env({k: v for k, v in anciennes.items() if k in config.CLES and not actuelles.get(k)})
    os.remove(importe)
