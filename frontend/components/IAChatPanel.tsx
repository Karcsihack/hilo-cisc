import { useState, useRef, useEffect } from 'react';
import { usePathname } from 'next/navigation';
import { motion, AnimatePresence } from 'framer-motion';
import {
  X, Sparkles, Send, Loader2, Bot, User,
  ChevronDown, Trash2, AlertCircle, Copy, Check,
  ClipboardList, TrendingUp, AlertTriangle, Banknote,
  Megaphone, Scale, Monitor, Shield, UserCog, GraduationCap, Settings,
} from 'lucide-react';
import type { LucideProps } from 'lucide-react';
import type { ComponentType } from 'react';

/* ─── Types ──────────────────────────────────────────────── */
interface Mensaje {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  ts: Date;
  error?: boolean;
  fuente?: 'conocimiento_propio' | 'gemini' | 'base_datos';
}

interface GeminiHistorial {
  role: 'user' | 'model';
  parts: [{ text: string }];
}

/* ─── Sections config ────────────────────────────────────── */
const SECTIONS: { value: string; label: string; icon: ComponentType<LucideProps> }[] = [
  { value: '',               label: 'General',       icon: Bot           },
  { value: 'administracion', label: 'Administración', icon: ClipboardList  },
  { value: 'comercial',      label: 'Comercial',      icon: TrendingUp    },
  { value: 'siniestros',     label: 'Siniestros',     icon: AlertTriangle },
  { value: 'financiero',     label: 'Financiero',     icon: Banknote      },
  { value: 'marketing',      label: 'Marketing',      icon: Megaphone     },
  { value: 'legal',          label: 'Legal',          icon: Scale         },
  { value: 'informatica',    label: 'Informática',    icon: Monitor       },
  { value: 'seguridad',      label: 'Seguridad',      icon: Shield        },
  { value: 'rrhh',           label: 'RRHH',           icon: UserCog       },
  { value: 'formacion',      label: 'Formación',      icon: GraduationCap },
  { value: 'configuracion',  label: 'Configuración',   icon: Settings       },
];

/* ─── Helpers ────────────────────────────────────────────── */
function pathToSection(pathname: string): string {
  const seg = pathname.split('/').filter(Boolean)[0] ?? '';
  return seg.replace(/-/g, '');
}

function uid() {
  return Math.random().toString(36).slice(2, 10);
}

/* Render markdown-lite: bold **text**, code `text`, numbered/bullet lists */
function renderContent(text: string) {
  const lines = text.split('\n');
  return lines.map((line, i) => {
    // Bold
    const bolded = line.split(/\*\*(.*?)\*\*/g).map((part, j) =>
      j % 2 === 1 ? <strong key={j}>{part}</strong> : part
    );
    // Code inline
    const coded = bolded.flatMap((part, j) => {
      if (typeof part !== 'string') return [part];
      return part.split(/`([^`]+)`/g).map((p, k) =>
        k % 2 === 1
          ? <code key={`${j}-${k}`} className="bg-black/10 rounded px-1 text-[11px] font-mono">{p}</code>
          : p
      );
    });
    return (
      <span key={i} className="block">
        {coded}
        {i < lines.length - 1 && '\n'}
      </span>
    );
  });
}

/* ─── Props ──────────────────────────────────────────────── */
interface Props {
  isOpen: boolean;
  onClose: () => void;
}

/* ─── Component ──────────────────────────────────────────── */
export default function IAChatPanel({ isOpen, onClose }: Props) {
  const pathname = usePathname();
  const [mensajes, setMensajes]     = useState<Mensaje[]>([]);
  const [input, setInput]           = useState('');
  const [sending, setSending]       = useState(false);
  const [seccion, setSeccion]       = useState('');
  const [copied, setCopied]         = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef  = useRef<HTMLTextAreaElement>(null);

  // Auto-detect section from current path
  useEffect(() => {
    const detected = pathToSection(pathname);
    const match = SECTIONS.find(s => s.value === detected);
    if (match) setSeccion(match.value);
  }, [pathname]);

  // Scroll to bottom on new message
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [mensajes]);

  // Focus input when panel opens
  useEffect(() => {
    if (isOpen) {
      setTimeout(() => inputRef.current?.focus(), 200);
    }
  }, [isOpen]);

  const currentSection = SECTIONS.find(s => s.value === seccion) ?? SECTIONS[0];

  async function handleSend() {
    if (!input.trim() || sending) return;

    const userMsg: Mensaje = {
      id: uid(), role: 'user', content: input.trim(), ts: new Date(),
    };
    setMensajes(prev => [...prev, userMsg]);
    setInput('');
    setSending(true);

    // Build historial for API
    const historial: GeminiHistorial[] = mensajes
      .filter(m => !m.error)
      .map(m => ({
        role: m.role === 'user' ? 'user' : 'model',
        parts: [{ text: m.content }],
      }));

    try {
      const res = await fetch('/api/ia', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: userMsg.content,
          historial,
          seccion,
        }),
      });

      const data = await res.json();

      if (!res.ok || data.error) {
        setMensajes(prev => [...prev, {
          id: uid(), role: 'assistant', content: data.error ?? 'Error desconocido', ts: new Date(), error: true,
        }]);
      } else {
        setMensajes(prev => [...prev, {
          id: uid(), role: 'assistant', content: data.respuesta, ts: new Date(),
          fuente: data.fuente === 'conocimiento_propio' ? 'conocimiento_propio' : data.fuente === 'base_datos' ? 'base_datos' : 'gemini',
        }]);
      }
    } catch {
      setMensajes(prev => [...prev, {
        id: uid(), role: 'assistant', content: 'Error de red. Comprueba tu conexión.', ts: new Date(), error: true,
      }]);
    } finally {
      setSending(false);
      inputRef.current?.focus();
    }
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  }

  function copyMsg(id: string, text: string) {
    navigator.clipboard.writeText(text).then(() => {
      setCopied(id);
      setTimeout(() => setCopied(null), 1500);
    });
  }

  return (
    <AnimatePresence>
      {isOpen && (
        <>
          {/* Backdrop (mobile) */}
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
            className="fixed inset-0 z-40 bg-black/10 md:hidden"
          />

          {/* Panel */}
          <motion.div
            initial={{ x: '100%' }}
            animate={{ x: 0 }}
            exit={{ x: '100%' }}
            transition={{ type: 'spring', damping: 30, stiffness: 280 }}
            className="fixed right-0 top-16 bottom-0 z-50 flex flex-col bg-white border-l border-slate-200 shadow-2xl w-[420px]"
          >
            {/* ── Header ── */}
            <div className="flex items-center justify-between px-4 py-3 border-b border-slate-100 bg-gradient-to-r from-violet-600 to-purple-600 text-white">
              <div className="flex items-center gap-2.5">
                <div className="w-7 h-7 rounded-lg bg-white/20 flex items-center justify-center">
                  <Sparkles className="w-4 h-4" />
                </div>
                <div>
                  <p className="font-semibold text-sm leading-tight">Asistente IA</p>
                  <p className="text-[11px] text-white/70 leading-tight">Conocimiento propio + Gemini</p>
                </div>
              </div>
              <div className="flex items-center gap-1.5">
                {mensajes.length > 0 && (
                  <button
                    onClick={() => setMensajes([])}
                    title="Limpiar conversación"
                    className="p-1.5 rounded-lg hover:bg-white/20 transition-colors"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                )}
                <button
                  onClick={onClose}
                  aria-label="Cerrar panel IA"
                  className="p-1.5 rounded-lg hover:bg-white/20 transition-colors"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>

            {/* ── Context selector ── */}
            <div className="px-4 py-2.5 border-b border-slate-100 bg-slate-50">
              <div className="flex items-center gap-2">
                <span className="text-xs font-medium text-slate-500">Contexto:</span>
                <div className="relative flex-1">
                  <select
                    value={seccion}
                    onChange={e => setSeccion(e.target.value)}
                    aria-label="Sección de contexto"
                    className="w-full appearance-none bg-white border border-slate-200 rounded-lg pl-2.5 pr-7 py-1.5 text-xs font-medium text-slate-700 focus:outline-none focus:ring-2 focus:ring-violet-400"
                  >
                    {SECTIONS.map(s => (
                      <option key={s.value} value={s.value}>
                        {s.label}
                      </option>
                    ))}
                  </select>
                  <ChevronDown className="absolute right-2 top-1/2 -translate-y-1/2 w-3 h-3 text-slate-400 pointer-events-none" />
                </div>
              </div>
            </div>

            {/* ── Messages ── */}
            <div className="flex-1 overflow-y-auto px-4 py-4 space-y-4">
              {mensajes.length === 0 ? (
                <div className="flex flex-col items-center justify-center h-full text-center py-8">
                  <div className="w-14 h-14 rounded-2xl bg-gradient-to-br from-violet-100 to-purple-100 flex items-center justify-center mb-4">
                    <Sparkles className="w-7 h-7 text-violet-500" />
                  </div>
                  <p className="font-semibold text-slate-700 mb-1 flex items-center gap-1.5">
                    Asistente
                    {(() => { const Icon = currentSection.icon; return <Icon className="w-4 h-4 text-violet-500" />; })()}
                    {currentSection.label}
                  </p>
                  <p className="text-sm text-slate-400 max-w-[280px] leading-relaxed">
                    Pregúntame cualquier cosa sobre{' '}
                    <span className="text-violet-600 font-medium">
                      {currentSection.label === 'General' ? 'la correduría de seguros' : currentSection.label.toLowerCase()}
                    </span>.
                  </p>
                  {/* Suggested prompts */}
                  <div className="mt-6 space-y-2 w-full max-w-[300px]">
                    {getSuggestedPrompts(seccion).map((p, i) => (
                      <button
                        key={i}
                        onClick={() => { setInput(p); inputRef.current?.focus(); }}
                        className="w-full text-left text-xs px-3 py-2 rounded-xl border border-slate-200 hover:border-violet-300 hover:bg-violet-50 text-slate-600 transition-colors"
                      >
                        {p}
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                mensajes.map(m => (
                  <div key={m.id} className={`flex gap-2.5 ${m.role === 'user' ? 'flex-row-reverse' : 'flex-row'}`}>
                    {/* Avatar */}
                    <div className={`w-7 h-7 rounded-full flex items-center justify-center shrink-0 mt-0.5 ${
                      m.role === 'user'
                        ? 'bg-violet-600 text-white'
                        : m.error
                          ? 'bg-red-100 text-red-500'
                          : 'bg-gradient-to-br from-violet-100 to-purple-200'
                    }`}>
                      {m.role === 'user'
                        ? <User className="w-3.5 h-3.5" />
                        : m.error
                          ? <AlertCircle className="w-3.5 h-3.5" />
                          : <Bot className="w-3.5 h-3.5 text-violet-600" />
                      }
                    </div>

                    {/* Bubble */}
                    <div className={`group relative max-w-[80%] rounded-2xl px-3 py-2.5 text-[13px] leading-relaxed ${
                      m.role === 'user'
                        ? 'bg-violet-600 text-white rounded-tr-sm'
                        : m.error
                          ? 'bg-red-50 text-red-700 border border-red-200 rounded-tl-sm'
                          : 'bg-slate-100 text-slate-800 rounded-tl-sm'
                    }`}>
                      <div className="whitespace-pre-wrap">{renderContent(m.content)}</div>
                      <div className={`flex items-center gap-2 mt-1.5 ${m.role === 'user' ? 'justify-end' : ''}`}>
                        <p className={`text-[10px] ${m.role === 'user' ? 'text-white/60' : 'text-slate-400'}`}>
                          {m.ts.toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit' })}
                        </p>
                        {m.role === 'assistant' && !m.error && m.fuente && (
                          <span className={`inline-flex items-center gap-1 text-[9px] font-medium px-1.5 py-0.5 rounded-full ${
                            m.fuente === 'base_datos'
                              ? 'bg-blue-100 text-blue-700'
                              : m.fuente === 'conocimiento_propio'
                                ? 'bg-emerald-100 text-emerald-700'
                                : 'bg-violet-100 text-violet-700'
                          }`}>
                            {m.fuente === 'base_datos' ? '🗄️ Base de datos' : m.fuente === 'conocimiento_propio' ? '💡 Conocimiento propio' : '✨ Gemini'}
                          </span>
                        )}
                      </div>
                      {/* Copy button on assistant messages */}
                      {m.role === 'assistant' && !m.error && (
                        <button
                          onClick={() => copyMsg(m.id, m.content)}
                          className="absolute -right-1 -top-1 opacity-0 group-hover:opacity-100 transition-opacity bg-white border border-slate-200 rounded-lg p-1 shadow-sm"
                          title="Copiar"
                        >
                          {copied === m.id
                            ? <Check className="w-3 h-3 text-emerald-500" />
                            : <Copy className="w-3 h-3 text-slate-400" />
                          }
                        </button>
                      )}
                    </div>
                  </div>
                ))
              )}

              {/* Typing indicator */}
              {sending && (
                <div className="flex gap-2.5">
                  <div className="w-7 h-7 rounded-full bg-gradient-to-br from-violet-100 to-purple-200 flex items-center justify-center shrink-0">
                    <Bot className="w-3.5 h-3.5 text-violet-600" />
                  </div>
                  <div className="bg-slate-100 rounded-2xl rounded-tl-sm px-4 py-3 flex items-center gap-1">
                    <span className="w-1.5 h-1.5 bg-violet-400 rounded-full animate-bounce" />
                    <span className="w-1.5 h-1.5 bg-violet-400 rounded-full animate-bounce [animation-delay:150ms]" />
                    <span className="w-1.5 h-1.5 bg-violet-400 rounded-full animate-bounce [animation-delay:300ms]" />
                  </div>
                </div>
              )}
              <div ref={bottomRef} />
            </div>

            {/* ── Input ── */}
            <div className="px-4 pb-4 pt-2 border-t border-slate-100">
              <div className="flex items-end gap-2 bg-slate-50 rounded-2xl border border-slate-200 focus-within:border-violet-400 focus-within:ring-2 focus-within:ring-violet-100 transition-all p-1.5">
                <textarea
                  ref={inputRef}
                  value={input}
                  onChange={e => setInput(e.target.value)}
                  onKeyDown={handleKeyDown}
                  placeholder="Escribe tu pregunta... (Enter para enviar)"
                  aria-label="Mensaje para el asistente IA"
                  rows={1}
                  className="flex-1 resize-none bg-transparent text-sm text-slate-800 placeholder-slate-400 focus:outline-none px-2 py-1.5 max-h-32 min-h-[38px] leading-relaxed"
                  onInput={e => {
                    const el = e.currentTarget;
                    el.style.height = 'auto';
                    el.style.height = `${Math.min(el.scrollHeight, 128)}px`;
                  }}
                />
                <button
                  onClick={handleSend}
                  disabled={!input.trim() || sending}
                  aria-label="Enviar mensaje"
                  className="w-8 h-8 rounded-xl bg-violet-600 hover:bg-violet-700 disabled:bg-slate-200 disabled:cursor-not-allowed text-white flex items-center justify-center shrink-0 transition-colors"
                >
                  {sending
                    ? <Loader2 className="w-4 h-4 animate-spin" />
                    : <Send className="w-4 h-4" />
                  }
                </button>
              </div>
              <p className="text-[10px] text-slate-400 text-center mt-1.5">
                Shift+Enter para nueva línea · 💡 Local + ✨ Gemini
              </p>
            </div>
          </motion.div>
        </>
      )}
    </AnimatePresence>
  );
}

/* ─── Suggested prompts by section ─────────────────────────── */
function getSuggestedPrompts(seccion: string): string[] {
  const prompts: Record<string, string[]> = {
    administracion: [
      '¿Cómo tramitar un suplemento de ampliación?',
      '¿Cuándo hacer un reemplazo de póliza?',
      '¿Cómo calcular la liquidación de comisiones?',
    ],
    comercial: [
      '¿Cómo cualificar un candidato en el funnel?',
      'Ayúdame a redactar un email de seguimiento',
      '¿Qué técnicas de venta cruzada son más efectivas?',
    ],
    siniestros: [
      '¿Cuáles son los plazos para notificar un siniestro?',
      '¿Cómo gestionar un recobro por subrogación?',
      '¿Qué documentación necesito para abrir un siniestro?',
    ],
    financiero: [
      'Explícame el Modelo 347 para corredurías',
      '¿Cómo gestionar retenciones IRPF en comisiones?',
      '¿Qué diferencia hay entre prima neta y prima bruta?',
    ],
    marketing: [
      '¿Cómo diseñar una campaña de captación de clientes?',
      'Ideas para fidelizar asegurados existentes',
      '¿Qué métricas seguir en telemarketing de seguros?',
    ],
    legal: [
      '¿Cuál es el plazo de prescripción en seguros?',
      '¿Cómo presentar una reclamación al D.A.S.?',
      'Resumen de obligaciones LOPD para corredurías',
    ],
    rrhh: [
      '¿Cómo redactar un contrato de trabajo para un agente de seguros?',
      '¿Qué conceptos debe incluir la nómina de un comercial?',
      '¿Cuál es el proceso para gestionar una baja por enfermedad?',
    ],
    formacion: [
      '¿Qué cursos de formación continua necesita un agente de seguros en España?',
      '¿Cómo estructurar un plan de onboarding para nuevos comerciales?',
      '¿Qué certificaciones del sector asegurador son más valoradas?',
    ],
  };
  const general = [
    '¿Qué es una correduría de seguros?',
    '¿Cómo mejorar la retención de clientes?',
    '¿Cuáles son los ramos de seguros más rentables?',
  ];
  return prompts[seccion] ?? general;
}
