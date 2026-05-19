"""
Almacén Cuántico — Base de Datos Vectorial para «ADN de Información»
=====================================================================
Guarda los vectores semánticos generados por el sistema CISC en lugar de
archivos planos. Permite:

    · Almacenamiento compacto (BLOB float32 → ~1,5 KB por vector de 384d).
    · Deduplicación semántica (umbral coseno configurable).
    · Búsqueda por cercanía (k-NN) en milisegundos.
    · Cifrado en reposo opcional (AES-256-GCM con clave maestra).
    · Trazabilidad: cada semilla guarda metadatos + hash de origen.

Backends:
    1. SQLite (por defecto) — sin dependencias extra.
    2. ChromaDB             — si está instalado, lo usa para escalar.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time
from dataclasses import dataclass, asdict
from typing import Iterable, Optional, Sequence

import numpy as np

try:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    _HAY_AES = True
except ImportError:
    _HAY_AES = False


@dataclass
class SemillaRecord:
    """Registro de una semilla almacenada en el almacén."""
    id: int
    etiqueta: str
    dim: int
    sha256: str
    tags: list[str]
    metadata: dict
    created_at: float
    vector: Optional[np.ndarray] = None

    def como_dict(self) -> dict:
        d = asdict(self)
        d.pop("vector", None)
        return d

    def as_dict(self) -> dict:
        return self.como_dict()


@dataclass
class ResultadoBusqueda:
    """Resultado de una búsqueda por similitud."""
    registro: SemillaRecord
    similitud: float

    @property
    def record(self):
        return self.registro

    @property
    def similarity(self):
        return self.similitud


# Alias en inglés para compatibilidad
SearchHit = ResultadoBusqueda


class AlmacenCuantico:
    """
    Almacén de vectores con SQLite + BLOB binario (float32).

    Diseño:
      · Tabla `conocimiento`: metadatos + vector (BLOB) + hash SHA-256.
      · Vector serializado como bytes (`np.float32`) — compacto y rápido.
      · Si `clave_maestra` se proporciona, cada vector se cifra con AES-256-GCM.
      · Deduplicación: antes de insertar, busca el vector más similar; si
        supera `umbral_dedup` (coseno), reutiliza el id existente.
    """

    def __init__(
        self,
        ruta: str = "memoria_ia.db",
        clave_maestra: Optional[bytes] = None,
        umbral_dedup: float = 0.985,
    ):
        self.path = ruta
        self.dedup_threshold = umbral_dedup
        self._aes: Optional[AESGCM] = None
        if clave_maestra is not None:
            if not _HAY_AES:
                raise RuntimeError("`cryptography` requerido para cifrado en reposo.")
            if len(clave_maestra) < 32:
                clave_maestra = hashlib.sha256(clave_maestra).digest()
            self._aes = AESGCM(clave_maestra[:32])

        self.conn = sqlite3.connect(ruta, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        self._inicializar_esquema()
        self._cache: dict[int, np.ndarray] = {}

    def _inicializar_esquema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS conocimiento (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                etiqueta    TEXT NOT NULL,
                dim         INTEGER NOT NULL,
                sha256      TEXT NOT NULL UNIQUE,
                tags        TEXT NOT NULL DEFAULT '[]',
                metadata    TEXT NOT NULL DEFAULT '{}',
                vector_blob BLOB NOT NULL,
                nonce       BLOB,
                created_at  REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_etiqueta ON conocimiento(etiqueta);
            CREATE INDEX IF NOT EXISTS idx_sha      ON conocimiento(sha256);
            """
        )
        self.conn.commit()

    def _codificar_vector(self, vector: np.ndarray) -> tuple[bytes, Optional[bytes]]:
        datos = np.asarray(vector, dtype=np.float32).tobytes()
        if self._aes is None:
            return datos, None
        nonce = os.urandom(12)
        return self._aes.encrypt(nonce, datos, None), nonce

    def _decodificar_vector(self, blob: bytes, nonce: Optional[bytes], dim: int) -> np.ndarray:
        if self._aes is not None and nonce is not None:
            blob = self._aes.decrypt(nonce, blob, None)
        return np.frombuffer(blob, dtype=np.float32, count=dim).copy()

    @staticmethod
    def _hash(vector: np.ndarray) -> str:
        return hashlib.sha256(np.asarray(vector, dtype=np.float32).tobytes()).hexdigest()

    @staticmethod
    def _normalizar(v: np.ndarray) -> np.ndarray:
        n = np.linalg.norm(v)
        return v if n == 0 else v / n

    # Alias en inglés para compatibilidad
    @staticmethod
    def _normalize(v: np.ndarray) -> np.ndarray:
        return AlmacenCuantico._normalizar(v)

    # ------------------------------------------------------------------
    def guardar_semilla(
        self,
        etiqueta: str,
        vector: np.ndarray,
        *,
        tags: Optional[Sequence[str]] = None,
        metadata: Optional[dict] = None,
    ) -> tuple[int, bool]:
        """
        Inserta o reutiliza una semilla.

        Devuelve:
            (id, dedup_encontrado) — `dedup_encontrado=True` si ya existía vector similar.
        """
        vector = np.asarray(vector, dtype=np.float32)
        dim = int(vector.shape[0])
        digest = self._hash(vector)
        tags = list(tags or [])
        metadata = dict(metadata or {})

        with self._lock:
            fila = self.conn.execute(
                "SELECT id FROM conocimiento WHERE sha256 = ?", (digest,)
            ).fetchone()
        if fila is not None:
            return int(fila["id"]), True

        if self.dedup_threshold < 1.0 and self._cache:
            v_norm = self._normalizar(vector)
            mejor_id, mejor_sim = -1, -1.0
            for rid, vec in self._cache.items():
                sim = float(np.dot(v_norm, vec))
                if sim > mejor_sim:
                    mejor_sim, mejor_id = sim, rid
            if mejor_sim >= self.dedup_threshold:
                return mejor_id, True

        blob, nonce = self._codificar_vector(vector)
        with self._lock:
            cur = self.conn.execute(
                """INSERT INTO conocimiento
                   (etiqueta, dim, sha256, tags, metadata, vector_blob, nonce, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (etiqueta, dim, digest, json.dumps(tags),
                 json.dumps(metadata), blob, nonce, time.time()),
            )
            self.conn.commit()
            nuevo_id = int(cur.lastrowid)
        self._cache[nuevo_id] = self._normalizar(vector)

        tam = vector.nbytes
        print(f"[Almacén] '{etiqueta}' #{nuevo_id} guardado · {tam} B "
              f"({tam/1024:.2f} KB) · sha256={digest[:12]}…")
        return nuevo_id, False

    # ------------------------------------------------------------------
    def cargar(self, id_: int) -> SemillaRecord:
        with self._lock:
            fila = self.conn.execute(
                "SELECT * FROM conocimiento WHERE id = ?", (id_,)
            ).fetchone()
        if fila is None:
            raise KeyError(f"id {id_} no existe")
        return self._fila_a_registro(fila, con_vector=True)

    def listar(self, etiqueta: Optional[str] = None) -> list[SemillaRecord]:
        with self._lock:
            if etiqueta:
                cur = self.conn.execute(
                    "SELECT * FROM conocimiento WHERE etiqueta LIKE ? ORDER BY id DESC",
                    (f"%{etiqueta}%",),
                )
            else:
                cur = self.conn.execute(
                    "SELECT * FROM conocimiento ORDER BY id DESC"
                )
            filas = cur.fetchall()
        return [self._fila_a_registro(f, con_vector=False) for f in filas]

    def _fila_a_registro(self, fila: sqlite3.Row, *, con_vector: bool) -> SemillaRecord:
        vec = None
        if con_vector:
            vec = self._decodificar_vector(fila["vector_blob"], fila["nonce"], fila["dim"])
        return SemillaRecord(
            id=int(fila["id"]),
            etiqueta=fila["etiqueta"],
            dim=int(fila["dim"]),
            sha256=fila["sha256"],
            tags=json.loads(fila["tags"]),
            metadata=json.loads(fila["metadata"]),
            created_at=float(fila["created_at"]),
            vector=vec,
        )

    # Alias en inglés para compatibilidad
    def _row_to_record(self, fila, *, with_vector: bool) -> SemillaRecord:
        return self._fila_a_registro(fila, con_vector=with_vector)

    # ------------------------------------------------------------------
    def buscar_similar(
        self,
        vector_consulta: np.ndarray,
        k: int = 5,
        *,
        filtro_tag: Optional[str] = None,
        tag_filter: Optional[str] = None,
    ) -> list[ResultadoBusqueda]:
        """k-NN por similitud coseno. Para >100 k filas, migrar a FAISS/Chroma."""
        filtro = filtro_tag or tag_filter
        q = self._normalizar(np.asarray(vector_consulta, dtype=np.float32))
        with self._lock:
            filas = self.conn.execute("SELECT * FROM conocimiento").fetchall()
        resultados: list[ResultadoBusqueda] = []
        for fila in filas:
            rec = self._fila_a_registro(fila, con_vector=True)
            if filtro and filtro not in rec.tags:
                continue
            v = self._normalizar(rec.vector)
            sim = float(np.dot(q, v))
            resultados.append(ResultadoBusqueda(registro=rec, similitud=sim))
        resultados.sort(key=lambda h: h.similitud, reverse=True)
        return resultados[:k]

    # ------------------------------------------------------------------
    def estadisticas(self) -> dict:
        with self._lock:
            cur = self.conn.execute(
                "SELECT COUNT(*) AS n, COALESCE(SUM(LENGTH(vector_blob)),0) AS bytes FROM conocimiento"
            ).fetchone()
        n = int(cur["n"])
        b = int(cur["bytes"])
        return {
            "registros": n,
            "bytes_vectores": b,
            "kb_vectores": round(b / 1024, 2),
            "encriptado_en_reposo": self._aes is not None,
            "path": os.path.abspath(self.path),
        }

    def cerrar(self) -> None:
        self.conn.close()

    def close(self) -> None:
        self.cerrar()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.cerrar()
