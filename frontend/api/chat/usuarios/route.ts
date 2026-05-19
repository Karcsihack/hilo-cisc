import { NextResponse } from 'next/server';
import { prisma } from '@/lib/prisma';

// GET /api/chat/usuarios — lista de usuarios activos para iniciar chat
export async function GET() {
  try {
    const usuarios = await prisma.user.findMany({
      where: { activo: true },
      select: { id: true, nombre: true, apellidos: true, rol: true, avatar: true },
      orderBy: [{ nombre: 'asc' }],
    });
    return NextResponse.json(usuarios);
  } catch {
    return NextResponse.json({ error: 'Error del servidor' }, { status: 500 });
  }
}
