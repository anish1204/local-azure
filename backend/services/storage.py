"""Blob storage service: safe path handling inside data/blob."""
from db.database import BLOB


def bpath(p):
    root = BLOB.resolve()
    f = (root / p).resolve()
    if root not in f.parents:
        raise ValueError("bad path")
    return f
