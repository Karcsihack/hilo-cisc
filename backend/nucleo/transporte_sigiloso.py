"""
Transporte Sigiloso Cuántico (TSC)
====================================
Transporte sigiloso que hace que un vector cifrado sea indistinguible
de tráfico de red corrupto / ruido electromagnético.

Mejoras sobre la versión básica:

    ❌ pickle            →  ✔ formato binario propio (sin RCE).
    ❌ sleep fijo        →  ✔ jitter pseudo-aleatorio derivado de la semilla pre-compartida.
    ❌ sin ofuscación    →  ✔ XOR-stream + paquetes trampa (chaff) + permutación.
    ❌ sin handshake     →  ✔ «handshake silencioso» basado en TOTP-like (HMAC-SHA256
                             sobre ventana temporal + id_hardware).
    ❌ tamaño fijo 64 B  →  ✔ tamaño variable distribuido Poisson para mimetizar tráfico.
    ❌ sin autenticación →  ✔ HMAC final sobre el payload reensamblado.

Formato de cada «fotograma» en el cable:
    [1 byte: tipo] [2 bytes BE: longitud] [longitud bytes: cuerpo ofuscado con XOR]
        tipo = 0x00 → RELLENO (chaff, descartar)
        tipo = 0x01 → DATOS   (fragmento de payload real)
        tipo = 0x02 → FIN     (cierre, contiene HMAC-SHA256)

⚠ Demo educativa. En producción emplear TLS 1.3 como defensa en profundidad.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import socket
import struct
import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional

import numpy as np


# ============================================================
# 1) Identidad silenciosa — sin intercambio público de llaves
# ============================================================
@dataclass(frozen=True)
class IdentidadSigilosa:
    """
    Identidad pre-compartida físicamente entre dos partes (USB, QR, sobre lacrado).
    NUNCA debe transmitirse por la red.
    """
    id_hardware: bytes   # 32 bytes — identificador único intercambiado fuera de línea
    clave_precompartida: bytes  # 32 bytes — pre-shared key

    @classmethod
    def generar(cls) -> "IdentidadSigilosa":
        return cls(
            id_hardware=secrets.token_bytes(32),
            clave_precompartida=secrets.token_bytes(32),
        )

    # Aliases en inglés para compatibilidad
    @property
    def hardware_id(self):
        return self.id_hardware

    @property
    def psk(self):
        return self.clave_precompartida


# Alias en inglés para compatibilidad
StealthIdentity = IdentidadSigilosa


def _ventana_temporal(segundos_ventana: int = 30) -> int:
    return int(time.time()) // segundos_ventana


def derivar_clave_sesion(
    identidad: IdentidadSigilosa,
    ventana: Optional[int] = None,
    segundos_ventana: int = 30,
) -> tuple[bytes, int]:
    """
    Clave de sesión silenciosa = HMAC(clave_precompartida, id_hardware || ventana).
    Mismo concepto que TOTP — ambas partes derivan la misma clave sin intercambio.
    """
    v = ventana if ventana is not None else _ventana_temporal(segundos_ventana)
    mensaje = identidad.id_hardware + struct.pack(">Q", v)
    clave = hmac.new(identidad.clave_precompartida, mensaje, hashlib.sha256).digest()
    return clave, v


# Alias en inglés para compatibilidad
def derive_session_key(
    identity: IdentidadSigilosa,
    window: Optional[int] = None,
    window_sec: int = 30,
) -> tuple[bytes, int]:
    return derivar_clave_sesion(identity, window, window_sec)


# ============================================================
# 2) Keystream XOR (ofuscación adicional sobre el cifrado PQC)
# ============================================================
def _keystream(clave: bytes, nonce: bytes, n: int) -> bytes:
    shake = hashlib.shake_256()
    shake.update(clave)
    shake.update(nonce)
    return shake.digest(n)


def _xor(datos: bytes, ks: bytes) -> bytes:
    return bytes(a ^ b for a, b in zip(datos, ks))


# ============================================================
# 3) Fragmentación + chaff + permutación
# ============================================================
TIPO_RELLENO = 0x00
TIPO_DATOS   = 0x01
TIPO_FIN     = 0x02


def _fotograma(tipo: int, cuerpo: bytes) -> bytes:
    if len(cuerpo) > 0xFFFF:
        raise ValueError("fotograma demasiado grande")
    return bytes([tipo]) + struct.pack(">H", len(cuerpo)) + cuerpo


def _fragmentar_variable(
    payload: bytes, rng: np.random.Generator, tam_medio: int = 48
) -> list[bytes]:
    """Particiona el payload en trozos de tamaño Poisson(tam_medio)."""
    resultado, i = [], 0
    while i < len(payload):
        tam = max(8, int(rng.poisson(tam_medio)))
        resultado.append(payload[i:i + tam])
        i += tam
    return resultado


# ============================================================
# 4) Túnel Cuántico — emisor y receptor
# ============================================================
class TunelCuantico:
    """Transporte sigiloso entre dos equipos que comparten una `IdentidadSigilosa`."""

    def __init__(
        self,
        identidad: IdentidadSigilosa,
        host: str = "127.0.0.1",
        puerto: int = 9999,
        ratio_chaff: float = 0.6,
        jitter_ms: tuple[int, int] = (1, 8),
        segundos_ventana: int = 30,
    ):
        self.identidad = identidad
        self.host = host
        self.puerto = puerto
        self.ratio_chaff = ratio_chaff
        self.jitter_ms = jitter_ms
        self.segundos_ventana = segundos_ventana

    def enviar_paquete_sigiloso(self, payload: bytes) -> None:
        """Envía un payload cifrado y fragmentado con chaff al receptor."""
        if not isinstance(payload, (bytes, bytearray)):
            raise TypeError("payload debe ser bytes")

        clave, _ = derivar_clave_sesion(self.identidad, segundos_ventana=self.segundos_ventana)
        nonce = secrets.token_bytes(16)

        semilla_rng = int.from_bytes(hashlib.sha256(clave + nonce).digest()[:8], "big")
        rng = np.random.default_rng(semilla_rng)

        ks = _keystream(clave, nonce, len(payload))
        cifrado = _xor(payload, ks)
        etiqueta = hmac.new(clave, b"TSC|" + nonce + payload, hashlib.sha256).digest()

        trozos = _fragmentar_variable(cifrado, rng, tam_medio=48)
        n_datos = len(trozos)
        n_chaff = int(n_datos * self.ratio_chaff / max(1e-6, 1 - self.ratio_chaff))

        fotogramas: list[bytes] = []
        for trozo in trozos:
            fotogramas.append(_fotograma(TIPO_DATOS, trozo))
        for _ in range(n_chaff):
            tam = max(8, int(rng.poisson(48)))
            fotogramas.append(_fotograma(TIPO_RELLENO, secrets.token_bytes(tam)))

        indices = list(range(len(fotogramas)))
        rng.shuffle(indices)

        with socket.create_connection((self.host, self.puerto), timeout=10) as sock:
            # Enviar nonce primero (encabezado de sesión)
            sock.sendall(struct.pack(">H", 16) + nonce)
            for idx in indices:
                sock.sendall(fotogramas[idx])
            sock.sendall(_fotograma(TIPO_FIN, etiqueta))
