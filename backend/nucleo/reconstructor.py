"""
Capa de Reconstrucción Semántica
==================================
A partir del «Vector de Intención», el receptor genera un resumen ejecutivo.

Estrategias (por orden de preferencia):
    1. Búsqueda por vecino más cercano contra una base local de plantillas
       (fragmentos típicos de negocio, finanzas, jurídico, etc.).
    2. Generación con LLM local si está disponible (transformers).
    3. Plantilla fija con etiquetas de la categoría más cercana.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

import numpy as np

from .compresor_semantico import CompresorSemantico


# Base mínima de «intenciones» prototípicas. En producción se cargaría de disco.
_PLANTILLAS_POR_DEFECTO: List[str] = [
    "Solicitud de transferencia bancaria entre cuentas corporativas.",
    "Informe trimestral de ingresos y gastos del área financiera.",
    "Notificación de incidente de seguridad en infraestructura crítica.",
    "Acuerdo de confidencialidad entre dos partes para un proyecto tecnológico.",
    "Informe técnico de auditoría con hallazgos y recomendaciones.",
    "Presupuesto comercial de servicios profesionales con importe y plazo.",
    "Comunicación interna sobre cambios en políticas de recursos humanos.",
    "Resumen de reunión estratégica con acuerdos y próximos pasos.",
    "Alerta de operación inusual detectada por el sistema antifraude.",
    "Propuesta de inversión con análisis de riesgo y rendimiento esperado.",
    "Renovación de póliza de seguro con modificación de coberturas.",
    "Siniestro declarado con apertura de expediente e instrucciones al perito.",
    "Póliza de seguro: datos del tomador, vehículo asegurado, coberturas contratadas, prima y período de vigencia.",
    "Liquidación de comisiones a agentes por producción del mes.",
    "Solicitud de cotización a compañías reaseguradoras para riesgo especial.",
]


@dataclass
class Reconstruccion:
    """Resultado de la reconstrucción semántica en el receptor."""
    resumen: str
    plantilla_coincidente: str
    confianza: float
    vector_reconstruido: np.ndarray

    # Alias en inglés para compatibilidad
    @property
    def summary(self):
        return self.resumen

    @property
    def matched_template(self):
        return self.plantilla_coincidente

    @property
    def confidence(self):
        return self.confianza

    @property
    def reconstructed_vector(self):
        return self.vector_reconstruido


# Alias en inglés
Reconstruction = Reconstruccion


class ReconstructorSemantico:
    """Reconstruye el significado a partir de un vector de intención."""

    def __init__(
        self,
        compresor: CompresorSemantico,
        plantillas: Optional[List[str]] = None,
    ):
        self.compresor = compresor
        self.plantillas = plantillas or _PLANTILLAS_POR_DEFECTO
        self._vecs_plantillas = np.stack(
            [self.compresor.codificar(t).vector.astype(np.float32) for t in self.plantillas]
        )

    # ------------------------------------------------------------------
    def reconstruir(self, vector_intencion: np.ndarray) -> Reconstruccion:
        """Busca la plantilla más cercana y genera el resumen ejecutivo."""
        v = vector_intencion.astype(np.float32)
        v = v / (np.linalg.norm(v) + 1e-9)
        T = self._vecs_plantillas / (
            np.linalg.norm(self._vecs_plantillas, axis=1, keepdims=True) + 1e-9
        )
        similitudes = T @ v
        idx = int(np.argmax(similitudes))
        confianza = float(similitudes[idx])

        plantilla = self.plantillas[idx]
        resumen = self._generar_resumen(plantilla, confianza)
        vec_recon = self.compresor.codificar(resumen).vector
        return Reconstruccion(
            resumen=resumen,
            plantilla_coincidente=plantilla,
            confianza=confianza,
            vector_reconstruido=vec_recon,
        )

    # Alias en inglés para compatibilidad
    def reconstruct(self, vector_intencion: np.ndarray) -> Reconstruccion:
        return self.reconstruir(vector_intencion)

    # ------------------------------------------------------------------
    @staticmethod
    def _generar_resumen(plantilla: str, confianza: float) -> str:
        return (
            f"[Resumen ejecutivo reconstruido | confianza={confianza:.3f}]\n"
            f"Intención detectada: {plantilla}\n"
            f"El emisor transmitió un mensaje cuyo vector de intención coincide "
            f"con la categoría anterior. No se reveló contenido sensible (filtrado en origen)."
        )

    # Alias en inglés para compatibilidad
    @staticmethod
    def _render_summary(plantilla: str, confianza: float) -> str:
        return ReconstructorSemantico._generar_resumen(plantilla, confianza)


# Alias en inglés para compatibilidad
SemanticReconstructor = ReconstructorSemantico
