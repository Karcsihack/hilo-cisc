"""
Capa de Integridad
==================
- Hash criptográfico (SHA-256) sobre el vector + metadatos.
- Validación semántica (similitud coseno entre vector original y vector
  recodificado del texto reconstruido).
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, asdict


@dataclass
class SobreIntegridad:
    """Sobre de integridad que viaja junto al payload cifrado."""
    sha256: str
    model_id: str
    dim: int
    sender_id: str

    def a_json(self) -> bytes:
        return json.dumps(asdict(self), sort_keys=True).encode("utf-8")

    def to_json(self) -> bytes:
        return self.a_json()

    @classmethod
    def desde_json(cls, datos: bytes) -> "SobreIntegridad":
        return cls(**json.loads(datos.decode("utf-8")))

    @classmethod
    def from_json(cls, datos: bytes) -> "SobreIntegridad":
        return cls.desde_json(datos)


# Alias en inglés para compatibilidad
IntegrityEnvelope = SobreIntegridad


class CapaIntegridad:
    """Sella y verifica la integridad de los vectores transmitidos."""

    @staticmethod
    def sellar(bytes_vector: bytes, *, model_id: str, dim: int, sender_id: str) -> SobreIntegridad:
        """Calcula el SHA-256 del vector y devuelve el sobre de integridad."""
        h = hashlib.sha256(bytes_vector).hexdigest()
        return SobreIntegridad(sha256=h, model_id=model_id, dim=dim, sender_id=sender_id)

    @staticmethod
    def verificar(bytes_vector: bytes, sobre: SobreIntegridad) -> bool:
        """Verifica que el hash del vector coincide con el sobre."""
        return hashlib.sha256(bytes_vector).hexdigest() == sobre.sha256

    @staticmethod
    def fidelidad_semantica(
        vec_original, vec_reconstruido, umbral: float = 0.85
    ) -> tuple[bool, float]:
        """Compara semánticamente el vector original con el reconstruido."""
        from .compresor_semantico import CompresorSemantico
        sim = CompresorSemantico.similitud_coseno(vec_original, vec_reconstruido)
        return sim >= umbral, sim

    # Aliases en inglés
    @staticmethod
    def seal(bytes_vector: bytes, *, model_id: str, dim: int, sender_id: str) -> SobreIntegridad:
        return CapaIntegridad.sellar(bytes_vector, model_id=model_id, dim=dim, sender_id=sender_id)

    @staticmethod
    def verify(bytes_vector: bytes, sobre: SobreIntegridad) -> bool:
        return CapaIntegridad.verificar(bytes_vector, sobre)

    @staticmethod
    def semantic_fidelity(vec_original, vec_reconstruido, threshold: float = 0.85):
        return CapaIntegridad.fidelidad_semantica(vec_original, vec_reconstruido, threshold)


# Alias en inglés para compatibilidad
IntegrityLayer = CapaIntegridad
