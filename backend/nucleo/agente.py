"""
Agentes Emisor y Receptor
==========================
Orquestan todas las capas: privacidad → compresión → integridad → PQC → reconstrucción.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from typing import Optional

import numpy as np

from .motor_privacidad import MotorPrivacidad, InformePrivacidad
from .compresor_semantico import CompresorSemantico, VectorIntencion
from .canal_pqc import KEMHibrido, CifradoAEAD
from .integridad import CapaIntegridad, SobreIntegridad
from .reconstructor import ReconstructorSemantico, Reconstruccion
from .handshake import ProtocoloConexion, ParamsSesion


@dataclass
class PaqueteTransmision:
    """Lo que viaja cifrado por la red entre los dos agentes."""
    kem_ct: bytes
    aead_nonce: bytes
    aead_ct: bytes
    envelope_json: bytes
    params_json: bytes
    auth_tag: bytes


# Alias en inglés para compatibilidad
WirePacket = PaqueteTransmision


# ============================================================
class AgenteReceptor:
    """Agente que recibe y reconstruye los mensajes cifrados."""

    def __init__(
        self,
        id_agente: str = "receptor-001",
        compresor: Optional[CompresorSemantico] = None,
    ):
        self.id_agente = id_agente
        self.compresor = compresor or CompresorSemantico()
        self.reconstructor = ReconstructorSemantico(self.compresor)
        self.protocolo = ProtocoloConexion()
        self._sk: Optional[bytes] = None
        self._pk: Optional[bytes] = None

    # ------------------- conexión -------------------
    def publicar_clave_publica(self) -> bytes:
        self._pk, self._sk = self.protocolo.receptor_hola()
        return self._pk

    # Alias en inglés para compatibilidad
    def publish_public_key(self) -> bytes:
        return self.publicar_clave_publica()

    # ------------------- recepción -------------------
    def recibir(self, paquete: PaqueteTransmision) -> tuple[Reconstruccion, dict]:
        """Recibe un paquete cifrado y devuelve la reconstrucción más un informe."""
        params = ParamsSesion(**json.loads(paquete.params_json.decode("utf-8")))
        ss = self.protocolo.receptor_finalizar(
            paquete.kem_ct, self._sk, params, paquete.auth_tag
        )
        cifrado = CifradoAEAD(ss)
        texto_plano = cifrado.descifrar(
            paquete.aead_nonce, paquete.aead_ct, aad=paquete.envelope_json
        )
        sobre = SobreIntegridad.desde_json(paquete.envelope_json)
        if not CapaIntegridad.verificar(texto_plano, sobre):
            raise ValueError("Hash SHA-256 inválido: carga útil corrupta.")

        intencion = VectorIntencion.desde_bytes(texto_plano, dim=sobre.dim, id_modelo=sobre.model_id)
        recon = self.reconstructor.reconstruir(intencion.vector)

        ok, sim = CapaIntegridad.fidelidad_semantica(
            intencion.vector, recon.vector_reconstruido, umbral=0.5
        )
        informe = {
            "envelope": asdict(sobre),
            "params": asdict(params),
            "semantic_fidelity_ok": ok,
            "semantic_similarity": sim,
            "wire_bytes": (
                len(paquete.kem_ct) + len(paquete.aead_ct) + len(paquete.aead_nonce)
                + len(paquete.envelope_json) + len(paquete.params_json) + len(paquete.auth_tag)
            ),
        }
        return recon, informe

    # Alias en inglés para compatibilidad
    def receive(self, paquete: PaqueteTransmision) -> tuple[Reconstruccion, dict]:
        return self.recibir(paquete)


# ============================================================
class AgenteEmisor:
    """Agente que sanitiza, comprime, cifra y envía mensajes."""

    def __init__(
        self,
        id_agente: str = "emisor-001",
        compresor: Optional[CompresorSemantico] = None,
        privacidad: Optional[MotorPrivacidad] = None,
    ):
        self.id_agente = id_agente
        self.compresor = compresor or CompresorSemantico()
        self.privacidad = privacidad or MotorPrivacidad()
        self.protocolo = ProtocoloConexion()

    # ------------------- envío -------------------
    def enviar(
        self, texto: str, clave_publica_receptor: bytes
    ) -> tuple[PaqueteTransmision, InformePrivacidad, VectorIntencion]:
        """Procesa y envía un texto de forma segura al receptor."""
        # 1. Filtrado de privacidad
        informe = self.privacidad.analizar(texto)

        # 2. Compresión semántica
        intencion = self.compresor.codificar(informe.texto_sanitizado)

        # 3. Integridad
        payload = intencion.a_bytes()
        sobre = CapaIntegridad.sellar(
            payload,
            model_id=intencion.id_modelo,
            dim=intencion.dim,
            sender_id=self.id_agente,
        )
        sobre_json = sobre.a_json()

        # 4. Conexión + KEM
        ct_kem, ss, params, etiqueta_auth = self.protocolo.emisor_abrir(
            clave_publica_receptor,
            model_id=intencion.id_modelo,
            dim=intencion.dim,
        )

        # 5. Cifrado AEAD
        cifrado = CifradoAEAD(ss)
        nonce, aead_ct = cifrado.cifrar(payload, aad=sobre_json)

        paquete = PaqueteTransmision(
            kem_ct=ct_kem,
            aead_nonce=nonce,
            aead_ct=aead_ct,
            envelope_json=sobre_json,
            params_json=params.a_bytes(),
            auth_tag=etiqueta_auth,
        )
        return paquete, informe, intencion

    # Alias en inglés para compatibilidad
    def send(
        self, texto: str, receiver_pk: bytes
    ) -> tuple[PaqueteTransmision, InformePrivacidad, VectorIntencion]:
        return self.enviar(texto, receiver_pk)


# Aliases en inglés para compatibilidad
SenderAgent = AgenteEmisor
ReceiverAgent = AgenteReceptor
