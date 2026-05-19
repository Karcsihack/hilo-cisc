'use client';

import { useState, useEffect, useRef, useCallback } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { X, MessageSquare, Plus, Send, Users, ArrowLeft, Search, Trash2 } from 'lucide-react';

const ROL_COLORS: Record<string, string> = {
  ADMIN:         'bg-red-100 text-red-700',
  DIRECTOR:      'bg-purple-100 text-purple-700',
  COMERCIAL:     'bg-emerald-100 text-emerald-700',
  ADMINISTRATIVO:'bg-blue-100 text-blue-700',
  MARKETING:     'bg-pink-100 text-pink-700',
  INFORMATICA:   'bg-cyan-100 text-cyan-700',
  RRHH:          'bg-rose-100 text-rose-700',
  FORMACION:     'bg-sky-100 text-sky-700',
  READONLY:      'bg-slate-100 text-slate-500',
};

interface ChatUsuario {
  id: string;
  nombre: string;
  apellidos: string;
  rol: string;
  avatar: string | null;
}

interface ChatMensaje {
  id: string;
  autorId: string;
  autorNombre: string;
  autorRol: string;
  texto: string;
  createdAt: string;
}

interface ChatConversacion {
  id: string;
  nombre: string | null;
  tipo: 'DIRECTO' | 'GRUPO';
  noLeidos: number;
  ultimoMensaje: ChatMensaje | null;
  participantes: { userId: string; usuario: ChatUsuario | null }[];
  updatedAt: string;
}

interface Props {
  isOpen: boolean;
  onClose: () => void;
  onUnreadChange?: (count: number) => void;
}

function getInitials(nombre: string): string {
  const parts = nombre.split(' ');
  return parts.slice(0, 2).map(p => p[0]).join('').toUpperCase();
}

function formatTime(iso: string): string {
  const d = new Date(iso);
  const now = new Date();
  const isToday = d.toDateString() === now.toDateString();
  const hora = d.toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit' });
  if (isToday) return `Hoy ${hora}`;
  const fecha = d.toLocaleDateString('es-ES', { day: '2-digit', month: 'short' });
  return `${fecha} ${hora}`;
}

export default function ChatPanel({ isOpen, onClose, onUnreadChange }: Props) {
  const [conversaciones, setConversaciones] = useState<ChatConversacion[]>([]);
  const [convActiva, setConvActiva] = useState<ChatConversacion | null>(null);
  const [mensajes, setMensajes] = useState<ChatMensaje[]>([]);
  const [texto, setTexto] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [mostrarNuevo, setMostrarNuevo] = useState(false);
  const [usuarios, setUsuarios] = useState<ChatUsuario[]>([]);
  const [busquedaUsuario, setBusquedaUsuario] = useState('');
  const [cargandoMensajes, setCargandoMensajes] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const mensajesRef = useRef<HTMLDivElement>(null);
  const textoRef = useRef<HTMLTextAreaElement>(null);
  const pollingRef = useRef<ReturnType<typeof setInterval> | null>(null);

  // ── Cargar conversaciones ──────────────────────────────────
  const cargarConversaciones = useCallback(async () => {
    try {
      const res = await fetch('/api/chat/conversaciones');
      if (!res.ok) return;
      const data: ChatConversacion[] = await res.json();
      setConversaciones(data);
      const total = data.reduce((s, c) => s + c.noLeidos, 0);
      onUnreadChange?.(total);
    } catch { /* silencioso */ }
  }, [onUnreadChange]);

  // ── Cargar mensajes de conversación activa ─────────────────
  const cargarMensajes = useCallback(async (convId: string) => {
    try {
      const res = await fetch(`/api/chat/conversaciones/${convId}/mensajes`);
      if (!res.ok) return;
      const data: ChatMensaje[] = await res.json();
      setMensajes(data);
      // Actualizar no leídos de la conversación activa a 0
      setConversaciones(prev =>
        prev.map(c => c.id === convId ? { ...c, noLeidos: 0 } : c)
      );
    } catch { /* silencioso */ }
  }, []);

  // ── Abrir panel: cargar conversaciones ────────────────────
  useEffect(() => {
    if (isOpen) {
      cargarConversaciones();
    } else {
      setConvActiva(null);
      setMensajes([]);
      setMostrarNuevo(false);
      setBusquedaUsuario('');
    }
  }, [isOpen, cargarConversaciones]);

  // ── Polling ────────────────────────────────────────────────
  useEffect(() => {
    if (!isOpen) {
      if (pollingRef.current) clearInterval(pollingRef.current);
      return;
    }
    pollingRef.current = setInterval(async () => {
      await cargarConversaciones();
      if (convActiva) await cargarMensajes(convActiva.id);
    }, 4000);
    return () => {
      if (pollingRef.current) clearInterval(pollingRef.current);
    };
  }, [isOpen, convActiva, cargarConversaciones, cargarMensajes]);

  // ── Abrir conversación ─────────────────────────────────────
  async function abrirConversacion(conv: ChatConversacion) {
    setConvActiva(conv);
    setCargandoMensajes(true);
    setMensajes([]);
    await cargarMensajes(conv.id);
    setCargandoMensajes(false);
    setTimeout(() => textoRef.current?.focus(), 50);
  }

  // Scroll al final cuando llegan mensajes
  useEffect(() => {
    if (mensajesRef.current) {
      mensajesRef.current.scrollTop = mensajesRef.current.scrollHeight;
    }
  }, [mensajes]);

  // ── Enviar mensaje ─────────────────────────────────────────
  async function enviar() {
    if (!texto.trim() || !convActiva || enviando) return;
    const textoEnvio = texto.trim();
    setTexto('');
    setErrorMsg(null);
    setEnviando(true);
    try {
      const res = await fetch(`/api/chat/conversaciones/${convActiva.id}/mensajes`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ texto: textoEnvio }),
      });
      if (res.ok) {
        await cargarMensajes(convActiva.id);
        await cargarConversaciones();
      } else if (res.status === 422) {
        const data = await res.json();
        setTexto(textoEnvio);
        setErrorMsg(data.error ?? 'Mensaje bloqueado por el filtro de contenido.');
        setTimeout(() => setErrorMsg(null), 6000);
      }
    } finally {
      setEnviando(false);
      textoRef.current?.focus();
    }
  }

  // ── Cerrar/eliminar conversación ────────────────────────
  async function cerrarConversacion(convId: string) {
    const res = await fetch(`/api/chat/conversaciones/${convId}`, { method: 'DELETE' });
    if (!res.ok) return;
    setConfirmDelete(null);
    if (convActiva?.id === convId) {
      setConvActiva(null);
      setMensajes([]);
    }
    await cargarConversaciones();
  }

  // ── Cargar usuarios para nuevo chat ───────────────────────
  async function abrirNuevo() {
    setMostrarNuevo(true);
    setConvActiva(null);
    if (usuarios.length === 0) {
      const res = await fetch('/api/chat/usuarios');
      if (res.ok) setUsuarios(await res.json());
    }
  }

  // ── Iniciar chat directo con usuario ──────────────────────
  async function iniciarChat(user: ChatUsuario) {
    const res = await fetch('/api/chat/conversaciones', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ tipo: 'DIRECTO', participantesIds: [user.id] }),
    });
    if (!res.ok) return;
    const { id } = await res.json();
    await cargarConversaciones();
    // Abrir la conversación
    const convs = await fetch('/api/chat/conversaciones').then(r => r.json()) as ChatConversacion[];
    const conv = convs.find(c => c.id === id);
    if (conv) {
      setConversaciones(convs);
      setMostrarNuevo(false);
      abrirConversacion(conv);
    }
  }

  const usuariosFiltrados = usuarios.filter(u =>
    `${u.nombre} ${u.apellidos}`.toLowerCase().includes(busquedaUsuario.toLowerCase()) ||
    u.rol.toLowerCase().includes(busquedaUsuario.toLowerCase())
  );

  if (!isOpen) return null;

  return (
    <motion.div
      initial={{ opacity: 0, x: 40, scale: 0.97 }}
      animate={{ opacity: 1, x: 0, scale: 1 }}
      exit={{ opacity: 0, x: 40, scale: 0.97 }}
      transition={{ duration: 0.2, ease: 'easeOut' }}
      className="fixed z-50 w-[700px] h-[560px] bg-white rounded-2xl shadow-2xl border border-slate-200 flex overflow-hidden"
      style={{ left: 'calc(50% - 245px)', top: 'calc(50% - 252px)' }}
    >
      {/* ── Columna izquierda: lista de conversaciones ────── */}
      <div className="w-60 shrink-0 flex flex-col border-r border-slate-100 bg-slate-50">
        {/* Header */}
        <div className="flex items-center justify-between px-4 py-3 border-b border-slate-200">
          <div className="flex items-center gap-2">
            <MessageSquare className="w-4 h-4 text-blue-500" />
            <span className="font-semibold text-slate-800 text-sm">Chat</span>
          </div>
          <div className="flex items-center gap-1">
            <button
              onClick={abrirNuevo}
              title="Nueva conversación"
              className="p-1 rounded-md hover:bg-slate-200 text-slate-500 hover:text-blue-600 transition-colors"
            >
              <Plus className="w-4 h-4" />
            </button>
            <button
              onClick={onClose}
              title="Cerrar"
              className="p-1 rounded-md hover:bg-slate-200 text-slate-400 hover:text-slate-600 transition-colors"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Lista */}
        <div className="flex-1 overflow-y-auto">
          {conversaciones.length === 0 ? (
            <div className="flex flex-col items-center justify-center h-full px-4 text-center">
              <MessageSquare className="w-8 h-8 text-slate-200 mb-2" />
              <p className="text-xs text-slate-400">Sin conversaciones aún.</p>
              <button
                onClick={abrirNuevo}
                className="mt-3 text-xs text-blue-600 hover:text-blue-700 font-medium"
              >
                + Nuevo chat
              </button>
            </div>
          ) : (
            conversaciones.map(conv => {
              const isActiva = convActiva?.id === conv.id;
              const nombreMostrado = conv.nombre ??
                conv.participantes.find(p => p.usuario)?.usuario
                  ? `${conv.participantes.find(p => p.usuario)?.usuario?.nombre} ${conv.participantes.find(p => p.usuario)?.usuario?.apellidos}`
                  : 'Conversación';

              return (
                <div key={conv.id} className={`relative group border-b border-slate-100 ${isActiva ? 'bg-blue-50 border-l-2 border-l-blue-500' : ''}`}>
                {confirmDelete === conv.id ? (
                  <div className="flex items-center justify-between px-3 py-2.5 bg-red-50">
                    <span className="text-xs text-red-700 font-medium">¿Eliminar conversación?</span>
                    <div className="flex gap-1">
                      <button
                        onClick={() => cerrarConversacion(conv.id)}
                        className="text-[11px] px-2 py-0.5 bg-red-600 text-white rounded font-semibold hover:bg-red-700"
                      >Sí</button>
                      <button
                        onClick={() => setConfirmDelete(null)}
                        className="text-[11px] px-2 py-0.5 bg-slate-200 text-slate-700 rounded font-semibold hover:bg-slate-300"
                      >No</button>
                    </div>
                  </div>
                ) : (
                <button
                  onClick={() => abrirConversacion(conv)}
                  className={`w-full text-left px-3 py-3 flex items-start gap-2.5 hover:bg-slate-100 transition-colors`}
                >
                  <div className="w-8 h-8 rounded-full bg-blue-600 flex items-center justify-center text-white text-[10px] font-bold shrink-0 overflow-hidden">
                    {conv.tipo === 'GRUPO'
                      ? <Users className="w-3.5 h-3.5" />
                      : (() => {
                          const otro = conv.participantes.find(p => p.usuario)?.usuario;
                          return otro?.avatar
                            ? <img src={otro.avatar} alt="" className="w-full h-full object-cover" />
                            : getInitials(nombreMostrado ?? 'U');
                        })()
                    }
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-semibold text-slate-800 truncate">{nombreMostrado}</span>
                      {conv.ultimoMensaje && (
                        <span className="text-[10px] text-slate-400 shrink-0 ml-1">
                          {formatTime(conv.ultimoMensaje.createdAt)}
                        </span>
                      )}
                    </div>
                    <div className="flex items-center justify-between mt-0.5">
                      <p className="text-[11px] text-slate-400 truncate">
                        {conv.ultimoMensaje?.texto ?? 'Sin mensajes'}
                      </p>
                      {conv.noLeidos > 0 && (
                        <span className="shrink-0 ml-1 min-w-[18px] h-[18px] bg-blue-500 text-white text-[9px] font-bold rounded-full flex items-center justify-center px-1">
                          {conv.noLeidos}
                        </span>
                      )}
                    </div>
                  </div>
                </button>
                )}
                {confirmDelete !== conv.id && (
                  <button
                    onClick={e => { e.stopPropagation(); setConfirmDelete(conv.id); }}
                    title="Eliminar conversación"
                    className="absolute right-2 bottom-2 p-1 rounded opacity-0 group-hover:opacity-100 transition-opacity hover:bg-red-100 text-slate-400 hover:text-red-500"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                )}
                </div>
              );
            })
          )}
        </div>
      </div>

      {/* ── Columna derecha ───────────────────────────────── */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Nuevo chat — selector de usuario */}
        {mostrarNuevo && (
          <div className="flex flex-col h-full">
            <div className="flex items-center gap-2 px-4 py-3 border-b border-slate-100">
              <button onClick={() => setMostrarNuevo(false)} title="Volver" className="text-slate-400 hover:text-slate-600">
                <ArrowLeft className="w-4 h-4" />
              </button>
              <span className="text-sm font-semibold text-slate-800">Nueva conversación</span>
            </div>
            <div className="px-4 pt-3">
              <div className="relative">
                <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-slate-400" />
                <input
                  autoFocus
                  value={busquedaUsuario}
                  onChange={e => setBusquedaUsuario(e.target.value)}
                  placeholder="Buscar usuario o rol..."
                  className="w-full pl-8 pr-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-400"
                />
              </div>
            </div>
            <div className="flex-1 overflow-y-auto px-2 pt-2">
              {usuariosFiltrados.map(u => (
                <button
                  key={u.id}
                  onClick={() => iniciarChat(u)}
                  className="w-full flex items-center gap-3 px-3 py-2.5 rounded-xl hover:bg-slate-50 transition-colors text-left"
                >
                  <div className="w-8 h-8 rounded-full bg-blue-600 flex items-center justify-center text-white text-xs font-bold shrink-0 overflow-hidden">
                    {u.avatar
                      ? <img src={u.avatar} alt="" className="w-full h-full object-cover" />
                      : getInitials(`${u.nombre} ${u.apellidos}`)}
                  </div>
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-medium text-slate-800">{u.nombre} {u.apellidos}</p>
                  </div>
                  <span className={`text-[10px] font-semibold px-1.5 py-0.5 rounded-full ${ROL_COLORS[u.rol] ?? 'bg-slate-100 text-slate-500'}`}>
                    {u.rol}
                  </span>
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Sin conversación seleccionada */}
        {!mostrarNuevo && !convActiva && (
          <div className="flex flex-col items-center justify-center h-full text-center px-6">
            <MessageSquare className="w-12 h-12 text-slate-200 mb-3" />
            <p className="text-sm font-medium text-slate-500">Selecciona una conversación</p>
            <p className="text-xs text-slate-400 mt-1">o inicia un chat nuevo</p>
            <button
              onClick={abrirNuevo}
              className="mt-4 flex items-center gap-2 px-4 py-2 bg-blue-600 text-white text-sm rounded-lg hover:bg-blue-700 transition-colors"
            >
              <Plus className="w-4 h-4" />
              Nuevo chat
            </button>
          </div>
        )}

        {/* Conversación activa */}
        {!mostrarNuevo && convActiva && (() => {
          const nombreConv = convActiva.nombre ??
            (convActiva.participantes.find(p => p.usuario)?.usuario
              ? `${convActiva.participantes.find(p => p.usuario)!.usuario!.nombre} ${convActiva.participantes.find(p => p.usuario)!.usuario!.apellidos}`
              : 'Conversación');
          const otroParticipante = convActiva.participantes.find(p => p.usuario)?.usuario;

          return (
            <>
              {/* Header conversación */}
              <div className="flex items-center gap-3 px-4 py-3 border-b border-slate-100 bg-white">
                <div className="w-8 h-8 rounded-full bg-blue-600 flex items-center justify-center text-white text-xs font-bold overflow-hidden">
                  {convActiva.tipo === 'GRUPO'
                    ? <Users className="w-4 h-4" />
                    : otroParticipante?.avatar
                      ? <img src={otroParticipante.avatar} alt="" className="w-full h-full object-cover" />
                      : getInitials(nombreConv)
                  }
                </div>
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-semibold text-slate-800 truncate">{nombreConv}</p>
                  {otroParticipante && (
                    <span className={`text-[10px] font-semibold px-1.5 py-0.5 rounded-full ${ROL_COLORS[otroParticipante.rol] ?? 'bg-slate-100 text-slate-500'}`}>
                      {otroParticipante.rol}
                    </span>
                  )}
                </div>
              </div>

              {/* Mensajes */}
              <div ref={mensajesRef} className="flex-1 overflow-y-auto px-4 py-3 space-y-3 bg-slate-50">
                {cargandoMensajes ? (
                  <div className="flex items-center justify-center h-full">
                    <div className="w-6 h-6 border-2 border-blue-400 border-t-transparent rounded-full animate-spin" />
                  </div>
                ) : mensajes.length === 0 ? (
                  <div className="flex items-center justify-center h-full">
                    <p className="text-sm text-slate-400">Sin mensajes aún. ¡Di hola!</p>
                  </div>
                ) : (
                  mensajes.map((m, i) => {
                    // Detectar si es "mío" — comparando con el último mensaje de la conversacion que sea del mismo autor
                    // Como no tenemos el userId del session en el cliente, usamos una heurística:
                    // el último autor del ultimoMensaje local vs el autorId
                    const esMio = mensajes.filter(x => x.autorId !== m.autorId).length > 0
                      ? m.autorId === mensajes.find(x => x.autorId !== mensajes[0].autorId)?.autorId
                        ? false
                        : i > 0 && mensajes[i - 1].autorId === m.autorId
                          ? mensajes[i - 1].autorId === mensajes[0].autorId
                          : true
                      : true;
                    // Simplificación: el "mío" es si el autor es siempre el mismo que el primero
                    // En realidad, necesitamos el userId de sesión. Los messages del API ya tienen autorId.
                    // Marcaremos como "mío" desde el cliente pasando el autorId en un data-attr y
                    // comparando con una clave local. Aquí simplificamos mostrando como "derecha" si
                    // el autorId coincide con el de los mensajes más recientes del mismo autor.
                    // TODO: el TopBar podría pasar el currentUserId al panel.

                    const showAvatar = i === 0 || mensajes[i - 1].autorId !== m.autorId;
                    const autorParticipante = convActiva.participantes.find(p => p.userId === m.autorId)?.usuario;
                    return (
                      <div key={m.id} className="flex flex-col gap-0.5">
                        {showAvatar && (
                          <div className="flex items-center gap-1.5">
                            <div className="w-5 h-5 rounded-full bg-blue-600 flex items-center justify-center text-white text-[9px] font-bold shrink-0 overflow-hidden">
                              {autorParticipante?.avatar
                                ? <img src={autorParticipante.avatar} alt="" className="w-full h-full object-cover" />
                                : getInitials(m.autorNombre)}
                            </div>
                            <span className="text-[11px] font-semibold text-slate-600">{m.autorNombre}</span>
                            <span className={`text-[9px] font-semibold px-1 py-0.5 rounded-full ${ROL_COLORS[m.autorRol] ?? 'bg-slate-100 text-slate-500'}`}>
                              {m.autorRol}
                            </span>
                            <span className="text-[10px] text-slate-400">{formatTime(m.createdAt)}</span>
                          </div>
                        )}
                        <div className="ml-6">
                          <div className="inline-block bg-white border border-slate-200 text-slate-700 text-sm px-3 py-1.5 rounded-xl rounded-tl-sm shadow-sm max-w-xs break-words">
                            {m.texto}
                          </div>
                        </div>
                      </div>
                    );
                  })
                )}
              </div>

              {/* Input */}
              <div className="flex flex-col gap-1 px-4 py-3 border-t border-slate-100 bg-white">
                {errorMsg && (
                  <div className="flex items-start gap-2 bg-red-50 border border-red-200 rounded-xl px-3 py-2 text-xs text-red-700">
                    <span className="shrink-0 mt-0.5">🚫</span>
                    <span>{errorMsg}</span>
                  </div>
                )}
              <div className="flex items-end gap-2">
                <textarea
                  ref={textoRef}
                  value={texto}
                  onChange={e => setTexto(e.target.value)}
                  onKeyDown={e => {
                    if (e.key === 'Enter' && !e.shiftKey) {
                      e.preventDefault();
                      enviar();
                    }
                  }}
                  rows={1}
                  placeholder="Escribe un mensaje..."
                  className="flex-1 resize-none border border-slate-200 rounded-xl px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-400 max-h-24 overflow-y-auto min-h-[38px]"
                />
                <button
                  onClick={enviar}
                  disabled={!texto.trim() || enviando}
                  title="Enviar mensaje"
                  className="p-2 bg-blue-600 text-white rounded-xl hover:bg-blue-700 transition-colors disabled:opacity-40 shrink-0"
                >
                  <Send className="w-4 h-4" />
                </button>
              </div>
              </div>
            </>
          );
        })()}
      </div>
    </motion.div>
  );
}
