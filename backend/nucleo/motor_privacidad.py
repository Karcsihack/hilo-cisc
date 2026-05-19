"""
Capa 1: Motor de Privacidad
============================
Detecta y enmascara datos sensibles antes de la compresión semántica.

- NER opcional con spaCy (es_core_news_md / en_core_web_sm).
- Reglas regex robustas para DNI, NIE, tarjetas (Luhn), IBAN, correos,
  teléfonos, importes monetarios.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Tuple, Optional

try:
    import spacy
    _HAY_SPACY = True
except ImportError:
    _HAY_SPACY = False


# --- Patrones de datos sensibles -----------------------------------------------
_PATRONES: dict[str, re.Pattern] = {
    "DNI_ES":  re.compile(r"\b\d{8}[A-HJ-NP-TV-Z]\b", re.IGNORECASE),
    "NIE_ES":  re.compile(r"\b[XYZ]\d{7}[A-HJ-NP-TV-Z]\b", re.IGNORECASE),
    "TARJETA": re.compile(r"\b(?:\d[ -]*?){13,19}\b"),
    "IBAN":    re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{11,30}\b"),
    "CORREO":  re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"),
    "TELEFONO": re.compile(r"(?:\+?\d{1,3}[\s-]?)?(?:\(?\d{2,4}\)?[\s-]?){2,4}\d{2,4}"),
    "IMPORTE":  re.compile(
        r"(?:(?:USD|EUR|ARS|MXN|COP|CLP|PEN|\$|€|£)\s?)?"
        r"\d{1,3}(?:[.,]\d{3})*(?:[.,]\d{1,2})?"
        r"\s?(?:USD|EUR|ARS|MXN|COP|CLP|PEN|\$|€|£|pesos|dólares|euros)",
        re.IGNORECASE,
    ),
}


def _luhn_ok(num: str) -> bool:
    """Comprobación del algoritmo de Luhn para números de tarjeta."""
    digitos = [int(c) for c in re.sub(r"\D", "", num)]
    if len(digitos) < 13:
        return False
    s, alt = 0, False
    for d in reversed(digitos):
        if alt:
            d *= 2
            if d > 9:
                d -= 9
        s += d
        alt = not alt
    return s % 10 == 0


@dataclass
class Hallazgo:
    """Representa un dato sensible detectado."""
    tipo: str
    texto: str
    inicio: int
    fin: int


@dataclass
class InformePrivacidad:
    """Resultado del análisis de privacidad."""
    texto_sanitizado: str
    hallazgos: List[Hallazgo] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.hallazgos)

    # Compatibilidad con el código que usa .findings y .sanitized_text
    @property
    def findings(self):
        return self.hallazgos

    @property
    def sanitized_text(self):
        return self.texto_sanitizado

    @property
    def count(self):
        return self.total


class MotorPrivacidad:
    """Detecta entidades sensibles y devuelve texto sanitizado."""

    _CHARS_BLOQUE_NER = 200_000
    _SOLAPAMIENTO_NER = 200

    def __init__(self, modelo_spacy: Optional[str] = None, usar_ner: bool = True):
        self.nlp = None
        self._candidatos_spacy = [modelo_spacy] if modelo_spacy else [
            "es_core_news_md", "es_core_news_sm", "en_core_web_sm"
        ]
        self._usar_ner = usar_ner
        self._nlp_cargado = False   # carga perezosa

    # ------------------------------------------------------------------
    def _cargar_nlp_si_necesario(self) -> None:
        """Carga el modelo spaCy la primera vez que se necesita (carga perezosa)."""
        if self._nlp_cargado:
            return
        self._nlp_cargado = True
        if self._usar_ner and _HAY_SPACY:
            for nombre in self._candidatos_spacy:
                if not nombre:
                    continue
                try:
                    print(f"[MotorPrivacidad] Cargando modelo NER '{nombre}'…")
                    self.nlp = spacy.load(nombre)
                    self.nlp.max_length = max(
                        self.nlp.max_length,
                        self._CHARS_BLOQUE_NER + 50_000,
                    )
                    print(f"[MotorPrivacidad] Modelo NER listo.")
                    break
                except Exception:
                    continue

    # ------------------------------------------------------------------
    def _hallazgos_ner(self, texto: str) -> List[Hallazgo]:
        """Ejecuta NER troceando si hace falta y reproyectando desplazamientos."""
        self._cargar_nlp_si_necesario()
        if self.nlp is None:
            return []
        resultado: List[Hallazgo] = []
        n = len(texto)
        if n <= self._CHARS_BLOQUE_NER:
            doc = self.nlp(texto)
            for ent in doc.ents:
                if ent.label_ in {"PER", "PERSON", "ORG", "LOC", "GPE", "MONEY"}:
                    resultado.append(Hallazgo(
                        f"NER_{ent.label_}", ent.text, ent.start_char, ent.end_char
                    ))
            return resultado

        paso = self._CHARS_BLOQUE_NER - self._SOLAPAMIENTO_NER
        vistos: set[Tuple[int, int, str]] = set()
        for inicio in range(0, n, paso):
            fin_bloque = min(n, inicio + self._CHARS_BLOQUE_NER)
            bloque = texto[inicio:fin_bloque]
            doc = self.nlp(bloque)
            for ent in doc.ents:
                if ent.label_ not in {"PER", "PERSON", "ORG", "LOC", "GPE", "MONEY"}:
                    continue
                pos_global = (inicio + ent.start_char, inicio + ent.end_char, ent.label_)
                if pos_global in vistos:
                    continue
                vistos.add(pos_global)
                resultado.append(Hallazgo(
                    f"NER_{ent.label_}", ent.text,
                    inicio + ent.start_char, inicio + ent.end_char,
                ))
        return resultado

    # ------------------------------------------------------------------
    def analizar(self, texto: str) -> InformePrivacidad:
        """Analiza el texto, enmascara datos sensibles y devuelve el informe."""
        hallazgos: List[Hallazgo] = []

        # Hallazgos por regex
        for tipo, patron in _PATRONES.items():
            for m in patron.finditer(texto):
                if tipo == "TARJETA" and not _luhn_ok(m.group()):
                    continue
                hallazgos.append(Hallazgo(tipo, m.group(), m.start(), m.end()))

        # Hallazgos NER
        hallazgos += self._hallazgos_ner(texto)

        # Ordenar y enmascarar
        hallazgos.sort(key=lambda h: h.inicio)
        texto_sanitizado = self._enmascarar(texto, hallazgos)
        return InformePrivacidad(texto_sanitizado=texto_sanitizado, hallazgos=hallazgos)

    # Alias en inglés para compatibilidad con código heredado
    def scan(self, texto: str) -> InformePrivacidad:
        return self.analizar(texto)

    # ------------------------------------------------------------------
    @staticmethod
    def _enmascarar(texto: str, hallazgos: List[Hallazgo]) -> str:
        """Sustituye los fragmentos sensibles por marcadores seguros."""
        partes: List[str] = []
        cursor = 0
        for h in hallazgos:
            if h.inicio < cursor:
                continue
            partes.append(texto[cursor:h.inicio])
            partes.append(f"[{h.tipo}_ENMASCARADO]")
            cursor = h.fin
        partes.append(texto[cursor:])
        return "".join(partes)
