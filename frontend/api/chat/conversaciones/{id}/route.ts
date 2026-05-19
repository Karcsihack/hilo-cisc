import { NextRequest, NextResponse } from 'next/server';
import { prisma } from '@/lib/prisma';

function getSessionUserId(req: NextRequest): string | null {
  const cookie = req.cookies.get('session')?.value;
  if (!cookie) return null;
  const dotIndex = cookie.lastIndexOf('.');
  if (dotIndex === -1) return null;
  return cookie.substring(0, dotIndex);
}

// GET /api/chat/conversaciones/[id] — detalle de una conversación con mensajes y participantes
export async function GET(
  req: NextRequest,
  { params }: { params: { id: string } }
) {
  try {
    const userId = getSessionUserId(req);
    if (!userId) return NextResponse.json({ error: 'No autenticado' }, { status: 401 });

    const { id } = params;

    // Verificar que el usuario es participante
    const participante = await prisma.chatParticipante.findUnique({
      where: { conversacionId_userId: { conversacionId: id, userId } },
    });
    if (!participante) return NextResponse.json({ error: 'Sin acceso' }, { status: 403 });

    const conversacion = await prisma.chatConversacion.findUnique({
      where: { id },
      include: {
        participantes: true,
        mensajes: {
          orderBy: { createdAt: 'asc' },
        },
      },
    });
    if (!conversacion) return NextResponse.json({ error: 'No encontrada' }, { status: 404 });

    // Enriquecer participantes con datos de usuario
    const userIds = conversacion.participantes.map(p => p.userId);
    const usuarios = await prisma.user.findMany({
      where: { id: { in: userIds } },
      select: { id: true, nombre: true, apellidos: true, rol: true, avatar: true },
    });
    const usuariosMap = Object.fromEntries(usuarios.map(u => [u.id, u]));

    return NextResponse.json({
      ...conversacion,
      participantes: conversacion.participantes.map(p => ({
        ...p,
        usuario: usuariosMap[p.userId] ?? null,
      })),
    });
  } catch (error) {
    console.error('GET /api/chat/conversaciones/[id]:', error);
    return NextResponse.json({ error: 'Error interno del servidor' }, { status: 500 });
  }
}

// PUT /api/chat/conversaciones/[id] — actualizar nombre de un grupo o marcar como leído
export async function PUT(
  req: NextRequest,
  { params }: { params: { id: string } }
) {
  try {
    const userId = getSessionUserId(req);
    if (!userId) return NextResponse.json({ error: 'No autenticado' }, { status: 401 });

    const { id } = params;

    // Verificar que el usuario es participante
    const participante = await prisma.chatParticipante.findUnique({
      where: { conversacionId_userId: { conversacionId: id, userId } },
    });
    if (!participante) return NextResponse.json({ error: 'Sin acceso' }, { status: 403 });

    const body = await req.json();
    const { nombre, marcarLeido } = body as { nombre?: string; marcarLeido?: boolean };

    // Marcar como leído: actualiza ultimaLectura del participante
    if (marcarLeido) {
      await prisma.chatParticipante.update({
        where: { conversacionId_userId: { conversacionId: id, userId } },
        data: { ultimaLectura: new Date() },
      });
    }

    // Renombrar (solo grupos)
    if (nombre !== undefined) {
      const conv = await prisma.chatConversacion.findUnique({ where: { id } });
      if (!conv) return NextResponse.json({ error: 'No encontrada' }, { status: 404 });
      if (conv.tipo !== 'GRUPO') {
        return NextResponse.json({ error: 'Solo se pueden renombrar grupos' }, { status: 400 });
      }
      await prisma.chatConversacion.update({
        where: { id },
        data: { nombre },
      });
    }

    return NextResponse.json({ ok: true });
  } catch (error) {
    console.error('PUT /api/chat/conversaciones/[id]:', error);
    return NextResponse.json({ error: 'Error interno del servidor' }, { status: 500 });
  }
}

// DELETE /api/chat/conversaciones/[id] — eliminar conversación
export async function DELETE(
  req: NextRequest,
  { params }: { params: { id: string } }
) {
  try {
    const userId = getSessionUserId(req);
    if (!userId) return NextResponse.json({ error: 'No autenticado' }, { status: 401 });

    const { id } = params;

    // Verificar que el usuario es participante
    const participante = await prisma.chatParticipante.findUnique({
      where: { conversacionId_userId: { conversacionId: id, userId } },
    });
    if (!participante) return NextResponse.json({ error: 'Sin acceso' }, { status: 403 });

    // Eliminar la conversación (cascade borra mensajes y participantes)
    await prisma.chatConversacion.delete({ where: { id } });

    return NextResponse.json({ ok: true });
  } catch (error) {
    console.error('DELETE /api/chat/conversaciones/[id]:', error);
    return NextResponse.json({ error: 'Error interno del servidor' }, { status: 500 });
  }
}
