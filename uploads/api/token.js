/**
 * POST /uploads/api/token: token para o site mandar vídeo, documento ou foto direto ao Blob,
 * em incoming/{usuário}/{uuid}.{ext}, na loja privada. A API pega o arquivo depois pelo caminho.
 * Variáveis: IRONRENT_BLOB_PRIVATE_TOKEN (obrigatória); IRONRENT_API_URL (opcional, padrão: /api no mesmo domínio).
 */
import { makeHandler } from '../lib/handler.js';

export const POST = makeHandler({
  token: process.env.IRONRENT_BLOB_PRIVATE_TOKEN,
  apiBase: process.env.IRONRENT_API_URL,
});
