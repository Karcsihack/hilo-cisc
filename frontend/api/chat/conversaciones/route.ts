import { NextRequest, NextResponse } from 'next/server';
import { prisma } from '@/lib/prisma';

function getUserId(req: NextRequest): string | null {
  const cookie = req.cookies.get('session')?.value;
  if (!cookie) return null;
  const lastDot = cookie.lastIndexOf('.');
  if (lastDot === -1) return null;
  return cookie.substring(0, lastDot);
}

// GET /api/chat/conversaciones — lista de conversaciones del usuario actual
export async function GET(req: NextRequest) {
  try {
    const userId = getUserId(req);
    if (!userId) return NextResponse.json({ error: 'No autenticado' }, { status: 401 });

    const participaciones = await prisma.chatParticipante.findMany({
      where: { userId },
      include: {
        conversacion: {
          include: {
            participantes: true,
            mensajes: {
              orderBy: { createdAt: 'desc' },
              take: 1,
            },
          },
        },
      },
      orderBy: { conversacion: { updatedAt: 'desc' } },
    });

    // Obtener datos de todos los usuarios involucrados
    const userIds = Array.from(new Set(
      participaciones.flatMap(p => p.conversacion.participantes.map(pt => pt.userId))
    ));
    const usuarios = await prisma.user.findMany({
      where: { id: { in: userIds } },
      select: { id: true, nombre: true, apellidos: true, rol: true, avatar: true },
    });
    const usuariosMap = Object.fromEntries(usuarios.map(u => [u.id, u]));

    const resultado = participaciones.map(p => {
      const conv = p.conversacion;
      const otrosParticipantes = conv.participantes.filter(pt => pt.userId !== userId);
      const ultimoMensaje = conv.mensajes[0] ?? null;

      // Contar no leídos
      const noLeidos = conv.mensajes.length === 0 ? 0 : 0; // se calcula abajo

      // Nombre: si es directo, nombre del otro usuario
      let nombre = conv.nombre;
      if (!nombre && conv.tipo === 'DIRECTO' && otrosParticipantes.length > 0) {
        const otro = usuariosMap[otrosParticipantes[0].userId];
        nombre = otro ? `${otro.nombre} ${otro.apellidos}` : 'Usuario';
      }

      return {
        id: conv.id,
        nombre,
        tipo: conv.tipo,
        ultimaLectura: p.ultimaLectura,
        ultimoMensaje,
        participantes: conv.participantes.map(pt => ({
          userId: pt.userId,
          usuario: usuariosMap[pt.userId] ?? null,
        })),
        updatedAt: conv.updatedAt,
      };
    });

    // Para cada conversación, contar mensajes no leídos
    const resultadoConNoLeidos = await Promise.all(resultado.map(async conv => {
      const participacion = participaciones.find(p => p.conversacion.id === conv.id);
      const noLeidos = await prisma.chatMensaje.count({
        where: {
          conversacionId: conv.id,
          autorId: { not: userId },
          createdAt: participacion?.ultimaLectura
            ? { gt: participacion.ultimaLectura }
            : undefined,
        },
      });
      return { ...conv, noLeidos };
    }));

    return NextResponse.json(resultadoConNoLeidos);
  } catch {
    return NextResponse.json({ error: 'Error del servidor' }, { status: 500 });
  }
}

// POST /api/chat/conversaciones — crear o recuperar conversación directa / crear grupo
export async function POST(req: NextRequest) {
  try {
    const userId = getUserId(req);
    if (!userId) return NextResponse.json({ error: 'No autenticado' }, { status: 401 });

    const body = await req.json();
    const { tipo, nombre, participantesIds } = body as {
      tipo: 'DIRECTO' | 'GRUPO';
      nombre?: string;
      participantesIds: string[];
    };

    if (!participantesIds || participantesIds.length === 0) {
      return NextResponse.json({ error: 'Se necesita al menos un participante' }, { status: 400 });
    }

    const todosIds = Array.from(new Set([userId, ...participantesIds]));

    // Para chat DIRECTO: reutilizar conversación existente si ya existe
    if (tipo === 'DIRECTO' && participantesIds.length === 1) {
      const otroId = participantesIds[0];
      const existente = await prisma.chatConversacion.findFirst({
        where: {
          tipo: 'DIRECTO',
          participantes: { some: { userId } },
          AND: [{ participantes: { some: { userId: otroId } } }],
        },
        include: { participantes: true },
      });

      if (existente) {
        return NextResponse.json({ id: existente.id, nuevo: false });
      }
    }

    // Crear nueva conversación
    const conv = await prisma.chatConversacion.create({
      data: {
        tipo,
        nombre: nombre ?? null,
        participantes: {
          create: todosIds.map(uid => ({ userId: uid })),
        },
      },
    });

    return NextResponse.json({ id: conv.id, nuevo: true }, { status: 201 });
  } catch {
    return NextResponse.json({ error: 'Error del servidor' }, { status: 500 });
  }
}
