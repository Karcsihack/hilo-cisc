'use client';

import { useState, useRef, useCallback, useEffect } from 'react';
import {
  BookOpen,
  Send,
  Loader2,
  Trash2,
  Copy,
  Check,
  ChevronDown,
  ChevronUp,
  Database,
  RefreshCw,
  Search,
  Sparkles,
  FileText,
  Cpu,
  Info,
  Zap,
} from 'lucide-react';

/* ─── Types ──────────────────────────────────────────────── */
interface Mensaje {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  ts: Date;
  contextoRAG?: Array<{ titulo: string; seccion: string | null; score: number }>;
  motor?: string;
}

interface HistorialItem {
  role: 'user' | 'assistant';
  content: string;
}

interface IndexStatus {
  totalChunks: number;
  fuentes: Array<{ nombre: string; chunks: number; tokens: number }>;
  ultimaIndexacion: string | null;
}

/* ─── Helpers ────────────────────────────────────────────── */
function uid() {
  return Math.random().toString(36).slice(2, 10);
}

/* ─── Code block renderer (reutilizado de ClaudeDevPanel) ── */
function renderMessage(text: string) {
  const parts = text.split(/(```[\s\S]*?```)/g);
  return parts.map((part, i) => {
    if (part.startsWith('```')) {
      const lines = part.slice(3).split('\n');
      const lang = lines[0].trim();
      const code = lines.slice(1).join('\n').replace(/```$/, '').trimEnd();
      return (
        <div key={i} className="my-3 rounded-xl overflow-hidden border border-slate-200">
          {lang && (
            <div className="flex items-center justify-between px-3 py-1.5 bg-slate-100 border-b border-slate-200">
              <span className="text-xs font-mono text-slate-500">{lang}</span>
              <CopyBtn text={code} />
            </div>
          )}
          <pre className="bg-slate-50 text-slate-800 text-xs font-mono leading-relaxed p-4 overflow-x-auto">
            <code>{code}</code>
          </pre>
        </div>
      );
    }
    return (
      <span key={i}>
        {part.split('\n').map((line, j, arr) => {
          const bold = line.split(/\*\*(.*?)\*\*/g).map((p, k) =>
            k % 2 === 1 ? <strong key={k} className="font-semibold">{p}</strong> : p,
          );
          const coded = bold.flatMap((p, k) => {
            if (typeof p !== 'string') return [p];
            return p.split(/`([^`]+)`/g).map((s, m) =>
              m % 2 === 1
                ? <code key={`${k}-${m}`} className="bg-blue-50 text-blue-700 rounded px-1 text-[11px] font-mono">{s}</code>
                : s,
            );
          });
          return (
            <span key={j}>
              {coded}
              {j < arr.length - 1 && <br />}
            </span>
          );
        })}
      </span>
    );
  });
}

function CopyBtn({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      onClick={() => {
        navigator.clipboard.writeText(text).then(() => {
          setCopied(true);
          setTimeout(() => setCopied(false), 2000);
        });
      }}
      className="text-slate-400 hover:text-slate-600 transition-colors"
      title="Copiar"
    >
      {copied ? <Check className="w-3.5 h-3.5 text-emerald-500" /> : <Copy className="w-3.5 h-3.5" />}
    </button>
  );
}

/* ─── Main Component ─────────────────────────────────────── */
export default function RAGChatPanel() {
  const [open, setOpen] = useState(false);
  const [mensajes, setMensajes] = useState<Mensaje[]>([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [motor, setMotor] = useState<'gemini' | 'claude'>('gemini');
  const [indexStatus, setIndexStatus] = useState<IndexStatus | null>(null);
  const [indexing, setIndexing] = useState(false);
  const [showStatus, setShowStatus] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  // Cargar estado del índice al abrir
  const loadIndex = useCallback(async () => {
    try {
      const res = await fetch('/api/ia/rag/indexar');
      if (res.ok) {
        const data = await res.json();
        setIndexStatus(data);
      }
    } catch { /* silencioso */ }
  }, []);

  const handleOpen = useCallback(() => {
    setOpen(true);
    loadIndex();
  }, [loadIndex]);

  useEffect(() => {
    if (open) {
      setTimeout(() => textareaRef.current?.focus(), 200);
    }
  }, [open]);

  // Indexar base de conocimiento
  async function handleIndex() {
    setIndexing(true);
    try {
      const res = await fetch('/api/ia/rag/indexar', { method: 'POST' });
      const data = await res.json();
      if (res.ok) {
        setMensajes(prev => [...prev, {
          id: uid(),
          role: 'assistant',
          content: `**Base de conocimiento indexada correctamente.**\n\n- **Chunks creados:** ${data.chunks}\n- **Tokens totales:** ${data.tokensTotal}\n- **Secciones:** ${data.secciones?.join(', ')}\n- **Fuente:** ${data.fuente}`,
          ts: new Date(),
        }]);
        await loadIndex();
      } else {
        setMensajes(prev => [...prev, {
          id: uid(),
          role: 'assistant',
          content: `Error al indexar: ${data.error}`,
          ts: new Date(),
        }]);
      }
    } catch {
      setMensajes(prev => [...prev, {
        id: uid(),
        role: 'assistant',
        content: 'Error de red al intentar indexar.',
        ts: new Date(),
      }]);
    } finally {
      setIndexing(false);
    }
  }

  // Enviar mensaje
  async function handleSend() {
    const msg = input.trim();
    if (!msg || sending) return;

    const userMsg: Mensaje = { id: uid(), role: 'user', content: msg, ts: new Date() };
    setMensajes(prev => [...prev, userMsg]);
    setInput('');
    setSending(true);

    setTimeout(() => bottomRef.current?.scrollIntoView({ behavior: 'smooth' }), 50);

    try {
      const historial: HistorialItem[] = mensajes.slice(-20).map(m => ({
        role: m.role,
        content: m.content,
      }));

      const res = await fetch('/api/ia/rag', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: msg, historial, motor, topK: 5 }),
      });

      const data = await res.json();

      if (!res.ok) {
        setMensajes(prev => [...prev, {
          id: uid(),
          role: 'assistant',
          content: `Error: ${data.error ?? 'Error desconocido'}`,
          ts: new Date(),
        }]);
        return;
      }

      setMensajes(prev => [...prev, {
        id: uid(),
        role: 'assistant',
        content: data.respuesta,
        ts: new Date(),
        contextoRAG: data.contextoRAG,
        motor: data.motor,
      }]);
    } catch {
      setMensajes(prev => [...prev, {
        id: uid(),
        role: 'assistant',
        content: 'Error de conexión. Comprueba tu red.',
        ts: new Date(),
      }]);
    } finally {
      setSending(false);
      setTimeout(() => bottomRef.current?.scrollIntoView({ behavior: 'smooth' }), 100);
    }
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  }

  return (
    <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden">
      {/* ── Header / Toggle ── */}
      <button
        onClick={() => (open ? setOpen(false) : handleOpen())}
        className="w-full flex items-center justify-between px-6 py-4 hover:bg-slate-50 transition-colors"
      >
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-blue-500 to-cyan-500 flex items-center justify-center">
            <BookOpen className="w-5 h-5 text-white" />
          </div>
          <div className="text-left">
            <p className="font-semibold text-slate-800 text-sm">Base de Conocimiento RAG</p>
            <p className="text-xs text-slate-500">
              Pregunta sobre arquitectura, patrones, modelos y convenciones del proyecto
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          {indexStatus && (
            <span className={`text-[10px] px-2 py-0.5 rounded-full font-medium ${
              indexStatus.totalChunks > 0
                ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                : 'bg-amber-50 text-amber-700 border border-amber-200'
            }`}>
              {indexStatus.totalChunks > 0
                ? `${indexStatus.totalChunks} chunks indexados`
                : 'Sin indexar'}
            </span>
          )}
          {open ? <ChevronUp className="w-5 h-5 text-slate-400" /> : <ChevronDown className="w-5 h-5 text-slate-400" />}
        </div>
      </button>

      {/* ── Cuerpo expandible ── */}
      {open && (
        <div className="border-t border-slate-100">
          {/* ── Toolbar ── */}
          <div className="px-4 py-2.5 border-b border-slate-100 bg-slate-50 flex items-center gap-2 flex-wrap">
            {/* Motor selector */}
            <div className="flex items-center gap-1 bg-white rounded-lg border border-slate-200 p-0.5">
              <button
                onClick={() => setMotor('gemini')}
                className={`text-xs px-2.5 py-1 rounded-md transition-colors ${
                  motor === 'gemini' ? 'bg-blue-500 text-white' : 'text-slate-600 hover:bg-slate-100'
                }`}
              >
                <Sparkles className="w-3 h-3 inline mr-1" />Gemini
              </button>
              <button
                onClick={() => setMotor('claude')}
                className={`text-xs px-2.5 py-1 rounded-md transition-colors ${
                  motor === 'claude' ? 'bg-orange-500 text-white' : 'text-slate-600 hover:bg-slate-100'
                }`}
              >
                <Cpu className="w-3 h-3 inline mr-1" />Claude
              </button>
            </div>

            <div className="flex-1" />

            {/* Index button */}
            <button
              onClick={handleIndex}
              disabled={indexing}
              className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg bg-blue-50 text-blue-700 border border-blue-200 hover:bg-blue-100 transition-colors disabled:opacity-50"
            >
              {indexing ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Database className="w-3.5 h-3.5" />}
              {indexing ? 'Indexando…' : 'Indexar base'}
            </button>

            {/* Status toggle */}
            <button
              onClick={() => setShowStatus(!showStatus)}
              title="Estado del índice"
              className="flex items-center gap-1 text-xs px-2.5 py-1.5 rounded-lg border border-slate-200 text-slate-500 hover:bg-slate-100 transition-colors"
            >
              <Info className="w-3.5 h-3.5" />
            </button>

            {/* Clear chat */}
            {mensajes.length > 0 && (
              <button
                onClick={() => setMensajes([])}
                className="flex items-center gap-1 text-xs px-2.5 py-1.5 rounded-lg border border-slate-200 text-slate-500 hover:bg-red-50 hover:text-red-600 transition-colors"
                title="Limpiar conversación"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            )}
          </div>

          {/* ── Index status ── */}
          {showStatus && indexStatus && (
            <div className="px-4 py-3 border-b border-slate-100 bg-blue-50/50">
              <div className="flex items-center gap-4 text-xs text-slate-600">
                <span><strong>Chunks:</strong> {indexStatus.totalChunks}</span>
                {indexStatus.fuentes.map(f => (
                  <span key={f.nombre}>
                    <FileText className="w-3 h-3 inline mr-0.5" />
                    {f.nombre}: {f.chunks} chunks, {f.tokens} tokens
                  </span>
                ))}
                {indexStatus.ultimaIndexacion && (
                  <span>
                    <RefreshCw className="w-3 h-3 inline mr-0.5" />
                    Última: {new Date(indexStatus.ultimaIndexacion).toLocaleString('es-ES')}
                  </span>
                )}
              </div>
            </div>
          )}

          {/* ── Empty state ── */}
          {mensajes.length === 0 && (
            <div className="px-6 py-10 text-center">
              <div className="w-14 h-14 rounded-2xl bg-gradient-to-br from-blue-100 to-cyan-100 flex items-center justify-center mx-auto mb-4">
                <Search className="w-7 h-7 text-blue-600" />
              </div>
              <h3 className="text-sm font-semibold text-slate-800 mb-1">Base de Conocimiento RAG</h3>
              <p className="text-xs text-slate-500 max-w-md mx-auto mb-4">
                Haz preguntas sobre la arquitectura, patrones de código, modelos de datos, convenciones UI
                o cualquier aspecto documentado del proyecto. La IA buscará contexto relevante antes de responder.
              </p>
              {(!indexStatus || indexStatus.totalChunks === 0) && (
                <button
                  onClick={handleIndex}
                  disabled={indexing}
                  className="inline-flex items-center gap-2 text-sm px-4 py-2 rounded-xl bg-blue-600 text-white hover:bg-blue-700 transition-colors disabled:opacity-50"
                >
                  {indexing ? <Loader2 className="w-4 h-4 animate-spin" /> : <Zap className="w-4 h-4" />}
                  {indexing ? 'Indexando base de conocimiento…' : 'Indexar base de conocimiento'}
                </button>
              )}
              {indexStatus && indexStatus.totalChunks > 0 && (
                <div className="flex flex-wrap gap-2 justify-center mt-2">
                  {[
                    '¿Qué modelos de datos tiene el proyecto?',
                    '¿Cómo es el patrón de página?',
                    '¿Qué componentes UI reutilizables hay?',
                    '¿Cómo funciona la autenticación?',
                  ].map(q => (
                    <button
                      key={q}
                      onClick={() => { setInput(q); textareaRef.current?.focus(); }}
                      className="text-xs px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-slate-600 hover:bg-blue-50 hover:border-blue-200 hover:text-blue-700 transition-colors"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* ── Mensajes ── */}
          {mensajes.length > 0 && (
            <div className="max-h-[500px] overflow-y-auto px-4 py-3 space-y-4">
              {mensajes.map(msg => (
                <div
                  key={msg.id}
                  className={`flex gap-3 ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
                >
                  {msg.role === 'assistant' && (
                    <div className="w-7 h-7 rounded-lg bg-gradient-to-br from-blue-500 to-cyan-500 flex items-center justify-center shrink-0 mt-0.5">
                      <BookOpen className="w-3.5 h-3.5 text-white" />
                    </div>
                  )}
                  <div
                    className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                      msg.role === 'user'
                        ? 'bg-blue-600 text-white'
                        : 'bg-slate-50 border border-slate-200 text-slate-700'
                    }`}
                  >
                    {msg.role === 'assistant' ? renderMessage(msg.content) : msg.content}

                    {/* Chips de contexto RAG */}
                    {msg.contextoRAG && msg.contextoRAG.length > 0 && (
                      <div className="mt-3 pt-2.5 border-t border-slate-200">
                        <p className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider mb-1.5">
                          Fuentes consultadas
                        </p>
                        <div className="flex flex-wrap gap-1">
                          {msg.contextoRAG.map((c, i) => (
                            <span
                              key={i}
                              className="inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full bg-blue-50 text-blue-600 border border-blue-100"
                              title={`${c.titulo} — ${c.score}% relevancia`}
                            >
                              <FileText className="w-2.5 h-2.5" />
                              {c.titulo.length > 30 ? c.titulo.slice(0, 30) + '…' : c.titulo}
                              <span className="text-blue-400">{c.score}%</span>
                            </span>
                          ))}
                        </div>
                      </div>
                    )}

                    {/* Metadata */}
                    {msg.role === 'assistant' && msg.motor && (
                      <div className="mt-1.5 flex items-center gap-2">
                        <span className="text-[10px] text-slate-400">
                          vía {msg.motor === 'claude' ? 'Claude' : 'Gemini'}
                        </span>
                        <CopyBtn text={msg.content} />
                      </div>
                    )}
                  </div>
                </div>
              ))}
              {sending && (
                <div className="flex gap-3 justify-start">
                  <div className="w-7 h-7 rounded-lg bg-gradient-to-br from-blue-500 to-cyan-500 flex items-center justify-center shrink-0">
                    <BookOpen className="w-3.5 h-3.5 text-white" />
                  </div>
                  <div className="bg-slate-50 border border-slate-200 rounded-2xl px-4 py-3">
                    <div className="flex items-center gap-2 text-sm text-slate-500">
                      <Loader2 className="w-4 h-4 animate-spin" />
                      <span>Buscando en la base de conocimiento…</span>
                    </div>
                  </div>
                </div>
              )}
              <div ref={bottomRef} />
            </div>
          )}

          {/* ── Input ── */}
          <div className="border-t border-slate-100 px-4 py-3 bg-white">
            <div className="flex items-end gap-2">
              <textarea
                ref={textareaRef}
                value={input}
                onChange={e => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder="Pregunta sobre el proyecto…"
                rows={1}
                className="flex-1 resize-none border border-slate-200 rounded-xl px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-400 min-h-[40px] max-h-[120px] overflow-hidden"
              />
              <button
                onClick={handleSend}
                disabled={!input.trim() || sending}
                className="p-2.5 rounded-xl bg-blue-600 text-white hover:bg-blue-700 transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
              >
                {sending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
