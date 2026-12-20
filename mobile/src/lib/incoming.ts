/** Caminho do envio direto ao Blob: incoming/{usuário}/{uuid}.{ext} (o formato que a API aceita em blob_path). */

const BY_TYPE: Record<string, string> = {
  'image/jpeg': '.jpg',
  'image/png': '.png',
  'image/webp': '.webp',
  'image/heic': '.heic',
  'image/heif': '.heif',
  'application/pdf': '.pdf',
  'video/mp4': '.mp4',
  'video/quicktime': '.mov',
  'video/webm': '.webm',
  'video/x-m4v': '.m4v',
};

/** Extensão do arquivo (do nome, ou do tipo quando o nome não tem); null se não der para saber. */
export function extFor(name: string, mimeType: string): string | null {
  const m = /\.([A-Za-z0-9]+)$/.exec(name);
  if (m) return m[1].length >= 2 && m[1].length <= 5 ? `.${m[1].toLowerCase()}` : null;
  return BY_TYPE[mimeType] ?? null;
}

export function incomingPath(userId: number, name: string, mimeType: string, id: string): string {
  return `incoming/${userId}/${id}${extFor(name, mimeType) ?? ''}`;
}
