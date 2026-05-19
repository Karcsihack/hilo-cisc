import { NextRequest, NextResponse } from 'next/server';
import { prisma } from '@/lib/prisma';
import { filtrarMensajeChat } from '@/lib/chatFilter';

function getUserId(req: NextRequest): string | null {
  const cookie = req.cookies.get('session')?.value;
  if (!cookie) return null;
  const lastDot = cookie.lastIndexOf('.');
  if (lastDot === -1) return null;
  return cookie.substring(0, lastDot);
}

// GET /api/chat/conversaciones/[id]/mensajes — obtener mensajes + marcar como leído
export async function GET(req: NextRequest, { params }: { params: { id: string } }) {
  try {
    const userId = getUserId(req);
    if (!userId) return NextResponse.json({ error: 'No autenticado' }, { status: 401 });

    const { id } = params;

    // Verificar que el usuario es participante
    const participante = await prisma.chatParticipante.findUnique({
      where: { conversacionId_userId: { conversacionId: id, userId } },
    });
    if (!participante) return NextResponse.json({ error: 'Sin acceso' }, { status: 403 });

    const mensajes = await prisma.chatMensaje.findMany({
      where: { conversacionId: id },
      orderBy: { createdAt: 'asc' },
      take: 100,
    });

    // Marcar como leído
    await prisma.chatParticipante.update({
      where: { conversacionId_userId: { conversacionId: id, userId } },
      data: { ultimaLectura: new Date() },
    });

    return NextResponse.json(mensajes);
  } catch {
    return NextResponse.json({ error: 'Error del servidor' }, { status: 500 });
  }
}

// POST /api/chat/conversaciones/[id]/mensajes — enviar mensaje
export async function POST(req: NextRequest, { params }: { params: { id: string } }) {
  try {
    const userId = getUserId(req);
    if (!userId) return NextResponse.json({ error: 'No autenticado' }, { status: 401 });

    const { id } = params;
    const body = await req.json();
    const { texto } = body;

    if (!texto?.trim()) {
      return NextResponse.json({ error: 'El mensaje no puede estar vacío' }, { status: 400 });
    }

    // Filtro de contenido: anti-enlace y anti-palabrotas
    const filtro = filtrarMensajeChat(texto.trim());
    if (filtro.bloqueado) {
      return NextResponse.json({ error: filtro.razon }, { status: 422 });
    }

    // Verificar participación
    const participante = await prisma.chatParticipante.findUnique({
      where: { conversacionId_userId: { conversacionId: id, userId } },
    });
    if (!participante) return NextResponse.json({ error: 'Sin acceso' }, { status: 403 });

    // Obtener datos del autor
    const autor = await prisma.user.findUnique({
      where: { id: userId },
      select: { nombre: true, apellidos: true, rol: true },
    });
    if (!autor) return NextResponse.json({ error: 'Usuario no encontrado' }, { status: 404 });

    const mensaje = await prisma.chatMensaje.create({
      data: {
        conversacionId: id,
        autorId: userId,
        autorNombre: `${autor.nombre} ${autor.apellidos}`,
        autorRol: autor.rol,
        texto: texto.trim(),
      },
    });

    // Actualizar updatedAt de la conversación y marcar lectura del remitente
    await prisma.$transaction([
      prisma.chatConversacion.update({
        where: { id },
        data: { updatedAt: new Date() },
      }),
      prisma.chatParticipante.update({
        where: { conversacionId_userId: { conversacionId: id, userId } },
        data: { ultimaLectura: new Date() },
      }),
    ]);

    return NextResponse.json(mensaje, { status: 201 });
  } catch {
    return NextResponse.json({ error: 'Error del servidor' }, { status: 500 });
  }
}
