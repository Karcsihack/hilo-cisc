"""CISC — Comunicación Inteligente Semántica y Cifrada (Post-Cuántica)."""

from .motor_privacidad import MotorPrivacidad, InformePrivacidad, Hallazgo
from .compresor_semantico import CompresorSemantico, VectorIntencion
from .canal_pqc import KEMReticular, KEMHibrido, CifradoAEAD
from .integridad import CapaIntegridad, SobreIntegridad
from .reconstructor import ReconstructorSemantico, Reconstruccion
from .handshake import ProtocoloConexion, ParamsSesion
from .agente import AgenteEmisor, AgenteReceptor, PaqueteTransmision
from .almacen import AlmacenCuantico, SemillaRecord, ResultadoBusqueda
from .transporte_sigiloso import IdentidadSigilosa, TunelCuantico, derivar_clave_sesion

__all__ = [
    "MotorPrivacidad", "InformePrivacidad", "Hallazgo",
    "CompresorSemantico", "VectorIntencion",
    "KEMReticular", "KEMHibrido", "CifradoAEAD",
    "CapaIntegridad", "SobreIntegridad",
    "ReconstructorSemantico", "Reconstruccion",
    "ProtocoloConexion", "ParamsSesion",
    "AgenteEmisor", "AgenteReceptor", "PaqueteTransmision",
    "AlmacenCuantico", "SemillaRecord", "ResultadoBusqueda",
    "IdentidadSigilosa", "TunelCuantico", "derivar_clave_sesion",
]
