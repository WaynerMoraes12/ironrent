/**
 * Arquivo no formulário de envio, no site. Com a API na Vercel (upload_mode 'blob'), o arquivo vai
 * direto ao Blob em incoming/{usuário}/{uuid}.{ext} (a função tem limite de 4,5 MB por pedido) e o
 * formulário leva só blob_path; a API confere, trata e apaga o recebido.
 */
import { upload } from '@vercel/blob/client';

import type { PickedFile } from '@/api/types';

import { extFor, incomingPath } from './incoming';
import type { UploadContext, UploadKind } from './upload';

export type { UploadContext, UploadKind } from './upload';

const TOKEN_URL = process.env.EXPO_PUBLIC_UPLOAD_TOKEN_URL ?? '/uploads/api/token';
const MULTIPART_FROM = 20 * 1024 * 1024; // vídeo grande vai em partes (retoma melhor em conexão ruim)

export async function attachFile(form: FormData, file: PickedFile, kind: UploadKind, ctx: UploadContext): Promise<void> {
  if (!file.file) throw new Error('Escolha o arquivo de novo.');
  if ((await ctx.mode()) !== 'blob') {
    form.append('file', file.file, file.name);
    return;
  }
  if (!extFor(file.name, file.mimeType)) throw new Error('Não deu para saber o formato do arquivo. Renomeie com a extensão (.mp4, .pdf, .jpg).');
  const pathname = incomingPath(await ctx.userId(), file.name, file.mimeType, crypto.randomUUID());
  const blob = await upload(pathname, file.file, {
    access: 'private',
    handleUploadUrl: TOKEN_URL,
    clientPayload: JSON.stringify({ kind }),
    headers: ctx.authorization ? { authorization: ctx.authorization } : undefined,
    contentType: file.mimeType || undefined,
    multipart: file.file.size > MULTIPART_FROM,
  });
  form.append('blob_path', blob.pathname);
}
