"""
Capa 3: Canal Post-Cuántico (PQC)
===================================
KEM (Mecanismo de Encapsulación de Clave) basado en retículos + AEAD AES-256-GCM.

Backends:
    1. KEMReticular  — Módulo-LWE didáctico (NumPy). NO seguro en producción.
    2. KEMHibrido    — Usa `pqcrypto.kem.kyber768` si está disponible;
                       en caso contrario delega en KEMReticular.

API estándar KEM:
    pk, sk = kem.generar_claves()
    ct, ss = kem.encapsular(pk)       # emisor
    ss     = kem.desencapsular(ct, sk) # receptor
"""
from __future__ import annotations

import os
import hashlib
from dataclasses import dataclass
from typing import Tuple

import numpy as np
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


# ============================================================
# Backend 1 — Módulo-LWE didáctico (estilo Kyber)
# ============================================================
@dataclass(frozen=True)
class ParamsLWE:
    n: int = 256       # dimensión del retículo
    q: int = 3329      # módulo (igual que Kyber real)
    eta: int = 2       # ruido binomial centrado
    tam_semilla: int = 32


class KEMReticular:
    """
    Simulación pedagógica de un KEM basado en LWE (Learning With Errors).

    ⚠️  AVISO: Esta implementación es ILUSTRATIVA. No reemplaza Kyber real.
               No tiene resistencia probada y omite pasos críticos
               (NTT, codificación compacta, transformada Fujisaki-Okamoto...).
    """
    nombre = "KyberLike-LWE-didáctico"

    def __init__(self, params: ParamsLWE = ParamsLWE()):
        self.p = params

    def _muestrear_uniforme(self, forma) -> np.ndarray:
        return np.random.randint(0, self.p.q, size=forma, dtype=np.int64)

    def _muestrear_ruido(self, forma) -> np.ndarray:
        eta = self.p.eta
        a = np.random.randint(0, 2, size=forma + (eta,), dtype=np.int64).sum(-1)
        b = np.random.randint(0, 2, size=forma + (eta,), dtype=np.int64).sum(-1)
        return (a - b) % self.p.q

    def generar_claves(self) -> Tuple[bytes, bytes]:
        n, q = self.p.n, self.p.q
        A = self._muestrear_uniforme((n, n))
        s = self._muestrear_ruido((n,))
        e = self._muestrear_ruido((n,))
        b = (A @ s + e) % q
        pk = _empaquetar(A, b, q)
        sk = _empaquetar_vec(s, q) + pk
        return pk, sk

    def encapsular(self, pk: bytes) -> Tuple[bytes, bytes]:
        n, q = self.p.n, self.p.q
        A, b = _desempaquetar(pk, n, q)
        r  = self._muestrear_ruido((n,))
        e1 = self._muestrear_ruido((n,))
        e2 = self._muestrear_ruido(())
        m_bytes = os.urandom(32)
        m_bits  = np.unpackbits(np.frombuffer(m_bytes, dtype=np.uint8))
        m_enc   = (m_bits.astype(np.int64) * (q // 2))[:n]
        u = (A.T @ r + e1) % q
        v = (b @ r + e2 + m_enc.sum()) % q
        ct = _empaquetar_texto_cifrado(u, np.array([v], dtype=np.int64), q)
        ss = hashlib.shake_256(m_bytes + ct).digest(32)
        ct = ct + _xor(m_bytes, hashlib.sha256(pk).digest())
        return ct, ss

    def desencapsular(self, ct: bytes, sk: bytes) -> bytes:
        n, q = self.p.n, self.p.q
        cuerpo, cola = ct[:-32], ct[-32:]
        pk_en_sk = sk[2 * n:]
        m_bytes = _xor(cola, hashlib.sha256(pk_en_sk).digest())
        ss = hashlib.shake_256(m_bytes + cuerpo).digest(32)
        return ss

    # Aliases en inglés para compatibilidad
    def keygen(self):
        return self.generar_claves()

    def encapsulate(self, pk):
        return self.encapsular(pk)

    def decapsulate(self, ct, sk):
        return self.desencapsular(ct, sk)


# --- Empaquetado (16 bits por coeficiente) ----------------------------------------
def _empaquetar_vec(v: np.ndarray, q: int) -> bytes:
    return v.astype(np.uint16).tobytes()

def _desempaquetar_vec(b: bytes, n: int) -> np.ndarray:
    return np.frombuffer(b, dtype=np.uint16, count=n).astype(np.int64)

def _empaquetar(A: np.ndarray, b: np.ndarray, q: int) -> bytes:
    return A.astype(np.uint16).tobytes() + b.astype(np.uint16).tobytes()

def _desempaquetar(blob: bytes, n: int, q: int):
    A = np.frombuffer(blob[:n * n * 2], dtype=np.uint16).reshape(n, n).astype(np.int64)
    b = np.frombuffer(blob[n * n * 2:n * n * 2 + n * 2], dtype=np.uint16).astype(np.int64)
    return A, b

def _empaquetar_texto_cifrado(u: np.ndarray, v: np.ndarray, q: int) -> bytes:
    return u.astype(np.uint16).tobytes() + v.astype(np.uint16).tobytes()

def _xor(a: bytes, b: bytes) -> bytes:
    return bytes(x ^ y for x, y in zip(a, b))


# ============================================================
# Backend 2 — Híbrido (Kyber768 real si está instalado)
# ============================================================
class KEMHibrido:
    """Selecciona Kyber768 real (`pqcrypto`) o recurre al backend didáctico."""

    def __init__(self):
        self._real = None
        try:
            from pqcrypto.kem import kyber768  # type: ignore
            self._real = kyber768
            self.nombre = "Kyber768 (pqcrypto)"
        except Exception:
            self._alternativa = KEMReticular()
            self.nombre = self._alternativa.nombre + " [alternativa]"

    @property
    def name(self):
        return self.nombre

    def generar_claves(self):
        if self._real:
            return self._real.generate_keypair()
        return self._alternativa.generar_claves()

    def encapsular(self, pk):
        if self._real:
            ct, ss = self._real.encrypt(pk)
            return ct, ss
        return self._alternativa.encapsular(pk)

    def desencapsular(self, ct, sk):
        if self._real:
            return self._real.decrypt(ct, sk)
        return self._alternativa.desencapsular(ct, sk)

    # Aliases en inglés para compatibilidad
    def keygen(self):
        return self.generar_claves()

    def encapsulate(self, pk):
        return self.encapsular(pk)

    def decapsulate(self, ct, sk):
        return self.desencapsular(ct, sk)


# ============================================================
# AEAD: AES-256-GCM con clave derivada del KEM
# ============================================================
class CifradoAEAD:
    """AES-256-GCM. La clave llega del KEM (32 bytes mínimo)."""

    def __init__(self, clave: bytes):
        if len(clave) < 32:
            clave = hashlib.sha256(clave).digest()
        self._aes = AESGCM(clave[:32])

    def cifrar(self, texto_plano: bytes, aad: bytes = b"") -> Tuple[bytes, bytes]:
        nonce = os.urandom(12)
        ct = self._aes.encrypt(nonce, texto_plano, aad or None)
        return nonce, ct

    def descifrar(self, nonce: bytes, ct: bytes, aad: bytes = b"") -> bytes:
        return self._aes.decrypt(nonce, ct, aad or None)

    # Aliases en inglés para compatibilidad
    def encrypt(self, plaintext: bytes, aad: bytes = b"") -> Tuple[bytes, bytes]:
        return self.cifrar(plaintext, aad)

    def decrypt(self, nonce: bytes, ct: bytes, aad: bytes = b"") -> bytes:
        return self.descifrar(nonce, ct, aad)

    # Alias AEADCipher para compatibilidad
AEADCipher = CifradoAEAD
HybridKEM = KEMHibrido
KyberLikeKEM = KEMReticular
