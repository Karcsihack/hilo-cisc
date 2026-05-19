import { NextRequest, NextResponse } from 'next/server';
import { prisma } from '@/lib/prisma';

function getUserId(req: NextRequest): string | null {
  const cookie = req.cookies.get('session')?.value;
  if (!cookie) return null;
  const lastDot = cookie.lastIndexOf('.');
  if (lastDot === -1) return null;
  return cookie.substring(0, lastDot);
}

// GET /api/chat/no-leidos — total de mensajes no leídos del usuario (para badge)
export async function GET(req: NextRequest) {
  try {
    const userId = getUserId(req);
    if (!userId) return NextResponse.json({ total: 0 });

    const participaciones = await prisma.chatParticipante.findMany({
      where: { userId },
      select: { conversacionId: true, ultimaLectura: true },
    });

    let total = 0;
    for (const p of participaciones) {
      const count = await prisma.chatMensaje.count({
        where: {
          conversacionId: p.conversacionId,
          autorId: { not: userId },
          createdAt: p.ultimaLectura ? { gt: p.ultimaLectura } : undefined,
        },
      });
      total += count;
    }

    return NextResponse.json({ total });
  } catch {
    return NextResponse.json({ total: 0 });
  }
}
