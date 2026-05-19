"""
Protocolo de Conexión (Handshake) CISC
=======================================
Negocia, antes del primer mensaje, los parámetros que ambas IAs deben
compartir para entenderse:

    1. Identificador del modelo de embeddings (id_modelo).
    2. Dimensión del vector de intención (dim).
    3. Algoritmo KEM PQC (nombre).
    4. Algoritmo AEAD (fijo: AES-256-GCM).
    5. Versión del protocolo.

Flujo:
    EMISOR                                       RECEPTOR
    ──────                                       ────────
    HOLA  ────────────────────────────────────►
                  ◄──────────── HOLA_ACK (+ pk_pqc)
    KEM.encapsular(pk_pqc) ──► (ct, ss)
    ETIQUETA_AUTH = HMAC(ss, params)
    SESION_ABIERTA(ct, params, ETIQUETA_AUTH) ──►
                                    receptor: ss = desencapsular(ct, sk)
                                    verifica HMAC → OK
                  ◄──────────── SESION_LISTA
"""
from __future__ import annotations

import hmac
import hashlib
import json
import secrets
from dataclasses import dataclass, asdict
from typing import Tuple

from .canal_pqc import KEMHibrido


VERSION_PROTOCOLO = "CISC/1.0"


@dataclass
class ParamsSesion:
    """Parámetros negociados durante la conexión entre agentes."""
    protocol: str
    model_id: str
    dim: int
    kem_name: str
    aead: str = "AES-256-GCM"
    nonce_handshake: str = ""

    def a_bytes(self) -> bytes:
        return json.dumps(asdict(self), sort_keys=True).encode("utf-8")

    def to_bytes(self) -> bytes:
        return self.a_bytes()


# Alias en inglés para compatibilidad
SessionParams = ParamsSesion


class ProtocoloConexion:
    """Coordina el intercambio de parámetros y claves entre dos agentes."""

    def __init__(self, kem: KEMHibrido | None = None):
        self.kem = kem or KEMHibrido()

    # ------------------------------------------------------------------
    def receptor_hola(self) -> Tuple[bytes, bytes]:
        """El receptor genera su par (pk, sk) y envía pk al emisor."""
        pk, sk = self.kem.generar_claves()
        return pk, sk

    # Alias en inglés para compatibilidad
    def receiver_hello(self) -> Tuple[bytes, bytes]:
        return self.receptor_hola()

    # ------------------------------------------------------------------
    def emisor_abrir(
        self, pk: bytes, model_id: str, dim: int
    ) -> Tuple[bytes, bytes, ParamsSesion, bytes]:
        """
        El emisor encapsula un secreto contra pk y produce:
            - ct (texto cifrado del KEM)
            - secreto_compartido
            - parámetros negociados
            - etiqueta_auth (HMAC sobre params con el secreto compartido)
        """
        ct, ss = self.kem.encapsular(pk)
        params = ParamsSesion(
            protocol=VERSION_PROTOCOLO,
            model_id=model_id,
            dim=dim,
            kem_name=self.kem.nombre,
            nonce_handshake=secrets.token_hex(16),
        )
        etiqueta = hmac.new(ss, params.a_bytes(), hashlib.sha256).digest()
        return ct, ss, params, etiqueta

    # Alias en inglés para compatibilidad
    def sender_open(
        self, pk: bytes, model_id: str, dim: int
    ) -> Tuple[bytes, bytes, ParamsSesion, bytes]:
        return self.emisor_abrir(pk, model_id, dim)

    # ------------------------------------------------------------------
    def receptor_finalizar(
        self, ct: bytes, sk: bytes, params: ParamsSesion, etiqueta_auth: bytes
    ) -> bytes:
        """
        El receptor desencapsula el secreto y verifica la etiqueta HMAC.
        Devuelve el secreto compartido si todo es correcto.
        """
        ss = self.kem.desencapsular(ct, sk)
        etiqueta_esperada = hmac.new(ss, params.a_bytes(), hashlib.sha256).digest()
        if not hmac.compare_digest(etiqueta_esperada, etiqueta_auth):
            raise ValueError("Fallo en la verificación HMAC: conexión rechazada.")
        return ss

    # Alias en inglés para compatibilidad
    def receiver_finalize(
        self, ct: bytes, sk: bytes, params: ParamsSesion, auth_tag: bytes
    ) -> bytes:
        return self.receptor_finalizar(ct, sk, params, auth_tag)


# Alias en inglés para compatibilidad
HandshakeProtocol = ProtocoloConexion
