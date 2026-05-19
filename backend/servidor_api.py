"""
CISC · Comunicación Inteligente Semántica y Cifrada — Servidor API
===================================================================
Backend Flask que expone los endpoints para el panel de control integrado
en el software de correduría de seguros.

Endpoints locales:
    POST /api/ingerir     → recibe texto o archivo, lo procesa por toda la pila
                            CISC y devuelve métricas + decisión reconstruida.
    GET  /api/hilo        → últimas decisiones recibidas.
    GET  /api/estado      → estado global (PQC activo, modelo, dimensión, almacén).
    POST /api/buscar      → búsqueda semántica en el almacén de semillas.

Endpoints de federación (inter-nodo):
    GET  /api/federacion/clave-publica     → devuelve la clave pública PQC de este nodo (hex).
    POST /api/federacion/empaquetar        → cifra un texto con la clave pública remota y devuelve el paquete base64.
    POST /api/federacion/recibir-semilla   → recibe y procesa un paquete cifrado de un nodo remoto.

Ejecutar:
    pip install -r requisitos.txt
    python servidor_api.py

Variables de entorno:
    CISC_HOST  (por defecto: 127.0.0.1)
    CISC_PORT  (por defecto: 5050)
"""
from __future__ import annotations

import base64
import io
import json
import os
import threading
from collections import deque
from datetime import datetime
from typing import Optional

try:
    from flask import Flask, jsonify, request
    from flask_cors import CORS
except ImportError as e:
    raise SystemExit(
        "Faltan dependencias. Ejecuta: pip install flask flask-cors"
    ) from e

from nucleo.agente import AgenteEmisor, AgenteReceptor, PaqueteTransmision
from nucleo.compresor_semantico import CompresorSemantico
from nucleo.motor_privacidad import MotorPrivacidad
from nucleo.almacen import AlmacenCuantico


# ============================================================
# Estado global en memoria
# ============================================================
class _Estado:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        print("[CISC] Cargando modelos semánticos…")
        self.compresor = CompresorSemantico()
        self.privacidad = MotorPrivacidad()
        self.emisor = AgenteEmisor(compresor=self.compresor, privacidad=self.privacidad)
        self.receptor = AgenteReceptor(compresor=self.compresor)
        self.clave_publica = self.receptor.publicar_clave_publica()
        ruta_almacen = os.path.join(os.path.dirname(__file__), "memoria_cisc.db")
        self.almacen = AlmacenCuantico(ruta_almacen, umbral_dedup=0.97)
        self.hilo: deque[dict] = deque(maxlen=50)
        self.contadores_privacidad: dict[str, int] = {}
        self.total_bytes_original = 0
        self.total_bytes_semilla = 0
        print(f"[CISC] Listo. Modelo: {self.compresor.model_id}")


_ESTADO: Optional[_Estado] = None


def obtener_estado() -> _Estado:
    global _ESTADO
    if _ESTADO is None:
        _ESTADO = _Estado()
    return _ESTADO


# ============================================================
# Lógica de procesamiento
# ============================================================
def _clasificar(plantilla: str, confianza: float = 1.0) -> tuple[str, str]:
    """Clasifica la intención y determina el estado de decisión."""
    # Si la similitud es baja, no forzar una categoría específica
    if confianza < 0.50:
        return ("Documento registrado", "Registrado")
    t = plantilla.lower()
    if any(p in t for p in ["póliza", "cobertura", "prima", "tomador", "vehículo", "asegurado", "auto", "seguro"]):
        return ("Póliza / Contrato de seguro", "Registrado")
    if any(p in t for p in ["transferencia", "factura", "pago", "liquidación"]):
        return ("Factura / Pago", "Pendiente de autorización")
    if any(p in t for p in ["contrato", "confidencialidad", "acuerdo"]):
        return ("Borrador de contrato", "Verificado")
    if any(p in t for p in ["auditoría", "incidente", "alerta", "siniestro"]):
        return ("Auditoría / Incidente", "Acción requerida")
    if any(p in t for p in ["inversión", "propuesta", "presupuesto"]):
        return ("Propuesta de inversión", "Pendiente de revisión")
    if any(p in t for p in ["reunión", "comunicación", "política", "renovación"]):
        return ("Memorándum interno", "Confirmado")
    if any(p in t for p in ["cotización", "reaseguro", "perito"]):
        return ("Operación aseguradora", "Registrada")
    return ("Mensaje genérico", "Registrado")


def _resumen_corto(plantilla: str) -> str:
    return plantilla if len(plantilla) <= 90 else plantilla[:87] + "…"


# ============================================================
# Auditoría — lectura del usuario desde cabeceras del proxy
# ============================================================
def _usuario_actual() -> dict:
    """Extrae el usuario autenticado de las cabeceras X-CMB-User-* que el
    proxy Next.js añade tras validar la sesión. Si faltan (acceso directo al
    puerto local, p.ej. por el propio launcher) se devuelve usuario 'sistema'.
    """
    try:
        h = request.headers
    except RuntimeError:
        return {"id": "sistema", "email": "", "nombre": "sistema", "rol": "SISTEMA"}
    return {
        "id":     h.get("X-CMB-User-Id")     or "sistema",
        "email":  h.get("X-CMB-User-Email")  or "",
        "nombre": h.get("X-CMB-User-Nombre") or "sistema",
        "rol":    (h.get("X-CMB-User-Rol")   or "SISTEMA").upper(),
    }


# ============================================================
# Serialización de paquetes para transporte HTTP (base64)
# ============================================================
def _paquete_a_dict(paquete: PaqueteTransmision) -> dict:
    """Convierte un PaqueteTransmision a dict serializable en JSON (campos → base64)."""
    return {
        "kem_ct":        base64.b64encode(paquete.kem_ct).decode(),
        "aead_nonce":    base64.b64encode(paquete.aead_nonce).decode(),
        "aead_ct":       base64.b64encode(paquete.aead_ct).decode(),
        "envelope_json": base64.b64encode(paquete.envelope_json).decode(),
        "params_json":   base64.b64encode(paquete.params_json).decode(),
        "auth_tag":      base64.b64encode(paquete.auth_tag).decode(),
    }


def _dict_a_paquete(d: dict) -> PaqueteTransmision:
    """Reconstruye un PaqueteTransmision desde un dict con campos base64."""
    return PaqueteTransmision(
        kem_ct=        base64.b64decode(d["kem_ct"]),
        aead_nonce=    base64.b64decode(d["aead_nonce"]),
        aead_ct=       base64.b64decode(d["aead_ct"]),
        envelope_json= base64.b64decode(d["envelope_json"]),
        params_json=   base64.b64decode(d["params_json"]),
        auth_tag=      base64.b64decode(d["auth_tag"]),
    )


def _procesar_texto(etiqueta: str, texto: str, usuario: dict | None = None) -> dict:
    """Ejecuta el pipeline CISC completo y devuelve el registro del hilo."""
    s = obtener_estado()
    usuario = usuario or {"id": "sistema", "email": "", "nombre": "sistema", "rol": "SISTEMA"}
    with s.lock:
        paquete, informe_priv, intencion = s.emisor.enviar(texto, s.clave_publica)
        recon, informe_recep = s.receptor.recibir(paquete)

        nuevo_id, dedup = s.almacen.guardar_semilla(
            etiqueta,
            intencion.vector.astype("float32"),
            tags=["ingesta-panel"],
            metadata={
                "id_modelo": intencion.id_modelo,
                "similitud": informe_recep["semantic_similarity"],
                "bytes_transmitidos": informe_recep["wire_bytes"],
                "bytes_original": len(texto.encode("utf-8")),
                "ts": datetime.utcnow().isoformat(timespec="seconds") + "Z",
                "usuario_id":     usuario["id"],
                "usuario_email":  usuario["email"],
                "usuario_nombre": usuario["nombre"],
                "usuario_rol":    usuario["rol"],
            },
        )

        bytes_original = len(texto.encode("utf-8"))
        bytes_semilla = informe_recep["wire_bytes"]
        s.total_bytes_original += bytes_original
        s.total_bytes_semilla += bytes_semilla
        for h in informe_priv.hallazgos:
            s.contadores_privacidad[h.tipo] = s.contadores_privacidad.get(h.tipo, 0) + 1

        etiqueta_intencion, estado_decision = _clasificar(recon.plantilla_coincidente, recon.confianza)
        elemento = {
            "id": nuevo_id,
            "etiqueta": etiqueta,
            "intencion": etiqueta_intencion,
            "resumen": _resumen_corto(recon.plantilla_coincidente),
            "decision": estado_decision,
            "similitud": round(informe_recep["semantic_similarity"], 3),
            "bytes_original": bytes_original,
            "bytes_semilla": bytes_semilla,
            "pct_ahorro": round((1 - bytes_semilla / max(1, bytes_original)) * 100, 2),
            "dedup": dedup,
            "hallazgos": [
                {"tipo": h.tipo, "vista_previa": h.texto[:24]}
                for h in informe_priv.hallazgos[:8]
            ],
            "ts": datetime.utcnow().isoformat(timespec="seconds") + "Z",
            "usuario": {
                "id":     usuario["id"],
                "email":  usuario["email"],
                "nombre": usuario["nombre"],
                "rol":    usuario["rol"],
            },
        }
        s.hilo.appendleft(elemento)
        return elemento


# ============================================================
# Aplicación Flask
# ============================================================
def crear_app() -> Flask:
    app = Flask(__name__)
    CORS(app, origins=["http://localhost:3000", "http://127.0.0.1:3000"])

    @app.get("/api/estado")
    def api_estado():
        s = obtener_estado()
        stats = s.almacen.estadisticas()
        ratio = (
            s.total_bytes_semilla / s.total_bytes_original * 100
            if s.total_bytes_original
            else 0.0
        )
        return jsonify({
            "pqc": {
                "activo": True,
                "kem": s.emisor.protocolo.kem.nombre,
                "aead": "AES-256-GCM",
            },
            "modelo": {
                "id": s.compresor.model_id,
                "dimension": s.compresor.dim,
            },
            "almacen": stats,
            "contadores_privacidad": s.contadores_privacidad,
            "totales": {
                "bytes_original": s.total_bytes_original,
                "bytes_semilla": s.total_bytes_semilla,
                "ratio_pct": round(ratio, 3),
            },
        })

    @app.get("/api/hilo")
    def api_hilo():
        s = obtener_estado()
        return jsonify(list(s.hilo))

    @app.delete("/api/hilo")
    def api_hilo_limpiar():
        s = obtener_estado()
        s.hilo.clear()
        s.contadores_privacidad.clear()
        s.total_bytes_original = 0
        s.total_bytes_semilla = 0
        return jsonify({"ok": True})

    def _recalcular_contadores(s: _Estado) -> None:
        """Recalcula contadores de privacidad y totales de bytes desde los elementos del hilo."""
        s.contadores_privacidad.clear()
        s.total_bytes_original = 0
        s.total_bytes_semilla = 0
        for elem in s.hilo:
            for h in elem.get("hallazgos", []):
                tipo = h.get("tipo", "")
                s.contadores_privacidad[tipo] = s.contadores_privacidad.get(tipo, 0) + 1
            s.total_bytes_original += elem.get("bytes_original", 0)
            s.total_bytes_semilla += elem.get("bytes_semilla", 0)

    @app.delete("/api/hilo/<int:elemento_id>")
    def api_hilo_borrar_elemento(elemento_id: int):
        s = obtener_estado()
        antes = len(s.hilo)
        nueva = deque((e for e in s.hilo if e.get("id") != elemento_id), maxlen=50)
        if len(nueva) == antes:
            return jsonify({"error": "Elemento no encontrado"}), 404
        s.hilo = nueva
        _recalcular_contadores(s)
        return jsonify({"ok": True})

    @app.post("/api/ingerir")
    def api_ingerir():
        """Acepta archivo (multipart) o JSON {etiqueta, texto}."""
        if "archivo" in request.files or "file" in request.files:
            f = request.files.get("archivo") or request.files.get("file")
            etiqueta = f.filename or "documento"
            try:
                raw = f.read()
                nombre = (f.filename or "").lower()
                if nombre.endswith(".pdf"):
                    try:
                        import pypdf
                        reader = pypdf.PdfReader(io.BytesIO(raw))
                        partes = []
                        for pagina in reader.pages:
                            t = pagina.extract_text()
                            if t:
                                partes.append(t)
                        texto = "\n".join(partes).strip()
                        if not texto:
                            return jsonify({"error": "El PDF no contiene texto extraíble (puede ser una imagen escaneada)."}), 422
                        # Limitar a 40 000 caracteres para que la vectorización no tarde eternamente
                        if len(texto) > 40_000:
                            texto = texto[:40_000]
                    except ImportError:
                        return jsonify({"error": "Instala pypdf para procesar PDFs: pip install pypdf"}), 500
                else:
                    texto = raw.decode("utf-8", errors="replace")
            except Exception as e:
                return jsonify({"error": f"No se pudo leer el archivo: {e}"}), 400
        else:
            datos = request.get_json(silent=True) or {}
            etiqueta = (datos.get("etiqueta") or datos.get("label") or "mensaje").strip()
            texto = (datos.get("texto") or datos.get("text") or "").strip()
            if not texto:
                return jsonify({"error": "El campo 'texto' es obligatorio."}), 400

        if len(texto) > 5_000_000:
            return jsonify({"error": "Documento demasiado grande (>5 MB)."}), 413

        try:
            elemento = _procesar_texto(etiqueta, texto, _usuario_actual())
            return jsonify(elemento)
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.post("/api/buscar")
    def api_buscar():
        """Búsqueda semántica en el almacén de semillas."""
        s = obtener_estado()
        datos = request.get_json(silent=True) or {}
        consulta = (datos.get("consulta") or datos.get("q") or "").strip()
        if not consulta:
            return jsonify([])
        v = s.compresor.codificar(consulta).vector.astype("float32")
        resultados = s.almacen.buscar_similar(v, k=5)
        return jsonify([
            {
                "id": r.registro.id,
                "etiqueta": r.registro.etiqueta,
                "similitud": round(r.similitud, 4),
                "tags": r.registro.tags,
                "metadata": r.registro.metadata,
            }
            for r in resultados
        ])

    # Ruta de comprobación de estado
    @app.get("/api/ping")
    def api_ping():
        return jsonify({"estado": "activo", "servicio": "CISC"})

    # ============================================================
    # Endpoints de Federación
    # ============================================================

    @app.get("/api/federacion/clave-publica")
    def api_federacion_clave_publica():
        """Devuelve la clave pública PQC de este nodo en hexadecimal."""
        s = obtener_estado()
        pk = s.receptor.publicar_clave_publica()
        return jsonify({
            "clave_publica_hex": pk.hex(),
            "kem": s.emisor.protocolo.kem.nombre,
            "ts": datetime.utcnow().isoformat(timespec="seconds") + "Z",
        })

    @app.post("/api/federacion/empaquetar")
    def api_federacion_empaquetar():
        """
        Cifra un texto usando la clave pública del nodo remoto.
        Body JSON: { "texto": "...", "etiqueta": "...", "clave_publica_hex": "..." }
        Devuelve el paquete serializado listo para enviar al nodo remoto.
        """
        s = obtener_estado()
        datos = request.get_json(silent=True) or {}
        texto = (datos.get("texto") or "").strip()
        etiqueta = (datos.get("etiqueta") or "mensaje-federado").strip()
        clave_hex = (datos.get("clave_publica_hex") or "").strip()

        if not texto:
            return jsonify({"error": "El campo 'texto' es obligatorio."}), 400
        if not clave_hex:
            return jsonify({"error": "El campo 'clave_publica_hex' es obligatorio."}), 400

        try:
            clave_remota = bytes.fromhex(clave_hex)
        except ValueError:
            return jsonify({"error": "clave_publica_hex no es un hex válido."}), 400

        if len(texto) > 500_000:
            return jsonify({"error": "Texto demasiado grande (>500 KB)."}), 413

        try:
            with s.lock:
                paquete, informe_priv, intencion = s.emisor.enviar(texto, clave_remota)
            return jsonify({
                "paquete": _paquete_a_dict(paquete),
                "etiqueta": etiqueta,
                "bytes_original": len(texto.encode("utf-8")),
                "bytes_paquete": sum(
                    len(v) for v in [
                        paquete.kem_ct, paquete.aead_nonce, paquete.aead_ct,
                        paquete.envelope_json, paquete.params_json, paquete.auth_tag,
                    ]
                ),
                "hallazgos_privacidad": len(informe_priv.hallazgos),
                "ts": datetime.utcnow().isoformat(timespec="seconds") + "Z",
            })
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.post("/api/federacion/recibir-semilla")
    def api_federacion_recibir_semilla():
        """
        Recibe y procesa un paquete cifrado enviado por un nodo remoto.
        Body JSON: { "paquete": {...base64 fields}, "etiqueta": "...", "nodo_origen": "..." }
        Descifra, reconstruye el mensaje y lo añade al hilo local.
        """
        s = obtener_estado()
        datos = request.get_json(silent=True) or {}
        paquete_dict = datos.get("paquete")
        etiqueta = (datos.get("etiqueta") or "federado").strip()
        nodo_origen = (datos.get("nodo_origen") or "nodo-remoto").strip()

        if not paquete_dict or not isinstance(paquete_dict, dict):
            return jsonify({"error": "Campo 'paquete' ausente o inválido."}), 400

        try:
            paquete = _dict_a_paquete(paquete_dict)
        except Exception as e:
            return jsonify({"error": f"Paquete malformado: {e}"}), 400

        usuario = _usuario_actual()

        try:
            with s.lock:
                recon, informe_recep = s.receptor.recibir(paquete)

                nuevo_id, dedup = s.almacen.guardar_semilla(
                    f"[{nodo_origen}] {etiqueta}",
                    recon.vector_reconstruido.astype("float32")
                    if hasattr(recon, "vector_reconstruido")
                    else s.compresor.codificar(recon.plantilla_coincidente).vector.astype("float32"),
                    tags=["federado", nodo_origen],
                    metadata={
                        "nodo_origen": nodo_origen,
                        "similitud": informe_recep["semantic_similarity"],
                        "bytes_recibidos": informe_recep["wire_bytes"],
                        "ts": datetime.utcnow().isoformat(timespec="seconds") + "Z",
                        "usuario_id":     usuario["id"],
                        "usuario_email":  usuario["email"],
                        "usuario_nombre": usuario["nombre"],
                        "usuario_rol":    usuario["rol"],
                    },
                )

                etiqueta_intencion, estado_decision = _clasificar(recon.plantilla_coincidente, recon.confianza)
                bytes_recibidos = informe_recep["wire_bytes"]

                elemento = {
                    "id": nuevo_id,
                    "etiqueta": f"[{nodo_origen}] {etiqueta}",
                    "intencion": etiqueta_intencion,
                    "resumen": _resumen_corto(recon.plantilla_coincidente),
                    "decision": estado_decision,
                    "similitud": round(informe_recep["semantic_similarity"], 3),
                    "bytes_original": bytes_recibidos,
                    "bytes_semilla": bytes_recibidos,
                    "pct_ahorro": 0.0,
                    "dedup": dedup,
                    "hallazgos": [],
                    "ts": datetime.utcnow().isoformat(timespec="seconds") + "Z",
                    "federado": True,
                    "nodo_origen": nodo_origen,
                    "usuario": {
                        "id":     usuario["id"],
                        "email":  usuario["email"],
                        "nombre": usuario["nombre"],
                        "rol":    usuario["rol"],
                    },
                }
                s.hilo.appendleft(elemento)

            return jsonify({"ok": True, "id": nuevo_id, "dedup": dedup, "decision": estado_decision})
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    return app


def main() -> None:
    app = crear_app()
    host = os.environ.get("CISC_HOST", "127.0.0.1")
    puerto = int(os.environ.get("CISC_PORT", "5050"))

    # Pre-inicializar el estado en segundo plano para que los modelos estén
    # listos antes de la primera petición real, sin bloquear el arranque.
    def _precarga():
        print("[CISC] Pre-cargando estado en segundo plano…")
        obtener_estado()
        print("[CISC] Pre-carga completada.")

    threading.Thread(target=_precarga, daemon=True).start()

    print(f"[CISC] Servidor disponible en http://{host}:{puerto}")
    app.run(host=host, port=puerto, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()
