"""
Capa 2: Compresor Semántico
============================
Convierte texto en un «Vector de Intención» (embedding denso).

- Backend principal: sentence-transformers (multilingüe).
- Alternativa determinista: hashing-trick → vector reproducible (sólo demo).

El vector se serializa en float16 para reducir el tamaño a ~25 % de float32
sin pérdida significativa de similitud coseno.
"""
from __future__ import annotations

import hashlib
import struct
from dataclasses import dataclass
from typing import Optional

import numpy as np

try:
    from sentence_transformers import SentenceTransformer
    _HAY_ST = True
except ImportError:
    _HAY_ST = False


@dataclass
class VectorIntencion:
    """Vector de intención generado a partir de un texto."""
    vector: np.ndarray   # float16
    dim: int
    id_modelo: str

    def a_bytes(self) -> bytes:
        return self.vector.astype(np.float16).tobytes()

    @classmethod
    def desde_bytes(cls, datos: bytes, dim: int, id_modelo: str) -> "VectorIntencion":
        v = np.frombuffer(datos, dtype=np.float16).reshape(dim)
        return cls(vector=v, dim=dim, id_modelo=id_modelo)

    # Aliases en inglés para compatibilidad
    def to_bytes(self) -> bytes:
        return self.a_bytes()

    @classmethod
    def from_bytes(cls, datos: bytes, dim: int, model_id: str) -> "VectorIntencion":
        return cls.desde_bytes(datos, dim, model_id)

    @property
    def model_id(self):
        return self.id_modelo


class CompresorSemantico:
    """Codifica texto → vector denso normalizado."""

    MODELO_POR_DEFECTO = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

    def __init__(self, nombre_modelo: Optional[str] = None, dim_alternativa: int = 384):
        self.nombre_modelo = nombre_modelo or self.MODELO_POR_DEFECTO
        self.dim_alternativa = dim_alternativa
        self._modelo = None          # carga perezosa: se inicializa en el primer uso
        self._modelo_cargado = False  # flag para evitar reintentos repetidos

    def _cargar_modelo_si_necesario(self) -> None:
        """Carga el modelo la primera vez que se necesita (carga perezosa)."""
        if self._modelo_cargado:
            return
        self._modelo_cargado = True
        if _HAY_ST:
            try:
                print(f"[CompresorSemantico] Cargando modelo '{self.nombre_modelo}'…")
                self._modelo = SentenceTransformer(self.nombre_modelo)
                print(f"[CompresorSemantico] Modelo listo (dim={self._modelo.get_sentence_embedding_dimension()}).")
            except Exception as e:
                print(f"[CompresorSemantico] No se pudo cargar {self.nombre_modelo}: {e}")
                self._modelo = None

    @property
    def dim(self) -> int:
        if self._modelo is not None:
            return int(self._modelo.get_sentence_embedding_dimension())
        return self.dim_alternativa

    @property
    def model_id(self) -> str:
        return self.nombre_modelo if self._modelo is not None else f"hashing-{self.dim_alternativa}"

    # ------------------------------------------------------------------
    def codificar(self, texto: str) -> VectorIntencion:
        """Convierte texto en vector de intención."""
        self._cargar_modelo_si_necesario()
        if self._modelo is not None:
            v = self._modelo.encode(texto, normalize_embeddings=True)
            v = np.asarray(v, dtype=np.float16)
        else:
            v = self._embedding_hashing(texto, self.dim_alternativa)
        return VectorIntencion(vector=v, dim=v.shape[0], id_modelo=self.model_id)

    # Alias en inglés para compatibilidad
    def encode(self, texto: str) -> VectorIntencion:
        return self.codificar(texto)

    # ------------------------------------------------------------------
    @staticmethod
    def _embedding_hashing(texto: str, dim: int) -> np.ndarray:
        """Embedding alternativo basado en hashing (sin dependencias externas)."""
        v = np.zeros(dim, dtype=np.float32)
        palabras = texto.lower().split()
        for pal in palabras:
            h = hashlib.sha256(pal.encode()).digest()
            for i in range(0, min(len(h), dim), 4):
                idx = struct.unpack_from(">I", h, i)[0] % dim
                v[idx] += 1.0
        n = np.linalg.norm(v)
        return (v / n if n > 0 else v).astype(np.float16)

    # ------------------------------------------------------------------
    @staticmethod
    def similitud_coseno(a: np.ndarray, b: np.ndarray) -> float:
        """Calcula la similitud coseno entre dos vectores."""
        a = a.astype(np.float32)
        b = b.astype(np.float32)
        na, nb = np.linalg.norm(a), np.linalg.norm(b)
        if na == 0 or nb == 0:
            return 0.0
        return float(np.dot(a, b) / (na * nb))

    # Alias en inglés
    @staticmethod
    def cosine(a: np.ndarray, b: np.ndarray) -> float:
        return CompresorSemantico.similitud_coseno(a, b)
