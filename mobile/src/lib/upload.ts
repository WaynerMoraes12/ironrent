/**
 * Arquivo no formulário de envio. No app nativo vai sempre junto (multipart), direto para a API.
 * A versão do site (upload.web.ts) manda ao Blob antes, quando a API roda na Vercel.
 */
import type { MediaKind, PickedFile } from '@/api/types';

export type UploadKind = MediaKind | 'FOTO';

export interface UploadContext {
  /** 'blob' quando a API pede envio direto ao Blob (GET /config, upload_mode). */
  mode: () => Promise<'multipart' | 'blob'>;
  userId: () => Promise<number>;
  authorization: string | null;
}

export async function attachFile(form: FormData, file: PickedFile, _kind: UploadKind, _ctx: UploadContext): Promise<void> {
  // React Native aceita { uri, name, type } no FormData
  form.append('file', { uri: file.uri, name: file.name, type: file.mimeType } as unknown as Blob);
}
