# Hilo — Habla. Nadie más escucha.

> La plataforma de comunicación profesional que el email nunca fue. Cifrado post-cuántico, búsqueda inteligente y privacidad automática — invisible para el usuario, implacable para los atacantes.

_Powered by CISC Protocol (Comunicación Inteligente Semántica y Cifrada)_

---

## ¿Qué es Hilo?

**Hilo** es la plataforma de mensajería profesional construida sobre el protocolo CISC. Combina tres tecnologías en una sola experiencia de usuario:

| Pilar                     | Qué hace                                                     | Por qué importa                                             |
| ------------------------- | ------------------------------------------------------------ | ----------------------------------------------------------- |
| **Semántica**             | Comprime el contenido a vectores de significado (embeddings) | Búsqueda por intención, no por palabras                     |
| **Cifrado post-cuántico** | ML-KEM (Kyber) + HMAC para autenticar cada mensaje           | Resistente a ordenadores cuánticos futuros                  |
| **Federación**            | Nodos independientes que se conectan entre sí                | Sin servidor central — cada organización controla sus datos |

---

## El problema que resuelve

El correo electrónico tiene 50 años. Fue diseñado para transmitir texto plano entre universidades. Hoy se usa para:

- Comunicar decisiones de negocio sensibles
- Enviar datos personales de clientes (RGPD)
- Coordinar procesos que requieren trazabilidad
- Colaborar entre empresas de un mismo sector

**Y no estaba diseñado para nada de eso.**

Hilo sí.

---

## Cómo funciona (sin tecnicismos)

1. El usuario redacta un mensaje en Hilo como haría en cualquier app.
2. Hilo extrae el "significado" del mensaje y lo almacena como vector matemático.
3. El contenido se cifra automáticamente antes de guardarse o transmitirse.
4. Si hay datos personales (DNI, teléfono, email), se enmascaran solos.
5. Cuando otro usuario busca "renovación de póliza de un cliente de Madrid", Hilo encuentra todos los mensajes relacionados aunque nadie haya escrito esas palabras exactas.

---

## Ventajas frente a alternativas

|                                   | Email | Slack/Teams | Hilo                       |
| --------------------------------- | ----- | ----------- | -------------------------- |
| Cifrado por defecto               | No    | Parcial     | **Hilo** ✓ (post-cuántico) |
| Búsqueda semántica                | No    | No          | **Hilo** ✓                 |
| Anonimización RGPD automática     | No    | No          | **Hilo** ✓                 |
| Sin servidor central              | No    | No          | **Hilo** ✓ (federado)      |
| Funciona sin internet             | No    | No          | **Hilo** ✓ (local-first)   |
| Resistente a computación cuántica | No    | No          | **Hilo** ✓                 |

---

## Protocolo CISC/1.0

El protocolo define:

- **Handshake**: Intercambio de claves KEM entre nodos antes de cualquier comunicación.
- **Semilla**: Unidad mínima de información — texto comprimido a vector + metadatos + cifrado.
- **Hilo**: Secuencia ordenada de semillas que forman una conversación o documento.
- **Federación**: Proceso por el que dos nodos CISC se reconocen mutuamente y pueden intercambiar hilos cifrados.

---

## Estado actual

- [x] Protocolo CISC/1.0 implementado y funcionando
- [x] Servidor API en Python (Flask) — ligero, embebible
- [x] Panel de usuario en Next.js
- [x] Federación entre nodos activa
- [x] Roles y permisos por usuario
- [x] Auditoría de actividad
- [ ] Protocolo publicado como estándar abierto
- [ ] SDK para integradores (Python, Node.js, REST)
- [ ] App móvil
- [ ] Certificación de seguridad independiente

---

## Contacto y propiedad

Este protocolo ha sido desarrollado de forma original y es propiedad de:

**Carlos Molina Bou (CMB)**  
NIF: 44.868.243-G  
Propietario de Hilo y del protocolo CISC

Si te interesa integrar Hilo, licenciar el protocolo CISC o colaborar en su estandarización, contacta directamente con el propietario.
