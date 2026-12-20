/** Rota que entrega ao site o token de envio direto ao Blob (handleUpload do @vercel/blob). */
import { handleUpload } from '@vercel/blob/client';

import { authorize, tokenOptions, UploadError } from './rules.js';

const json = (status, data) => new Response(JSON.stringify(data), { status, headers: { 'content-type': 'application/json' } });

/**
 * fetchImpl: fetch (injetável no teste). token: token da loja privada do Blob.
 * apiBase: endereço da API (ex.: https://dominio/api); POST {apiBase}/uploads/authorize confere o login e o limite.
 */
export function makeHandler({ fetchImpl = fetch, token, apiBase }) {
  return async function POST(request) {
    let body;
    try {
      body = await request.json();
    } catch {
      return json(400, { error: 'Pedido de envio inválido.' });
    }
    const authorization = request.headers.get('authorization');
    const base = (apiBase || new URL('/api', request.url).href).replace(/\/$/, '');
    const fetchMe = (auth) =>
      fetchImpl(`${base}/uploads/authorize`, { method: 'POST', headers: { authorization: auth }, signal: AbortSignal.timeout(8000) });
    try {
      const out = await handleUpload({
        token,
        request,
        body,
        onBeforeGenerateToken: async (pathname, clientPayload) => tokenOptions(pathname, clientPayload, await authorize(authorization, fetchMe)),
      });
      return json(200, out);
    } catch (e) {
      if (e instanceof UploadError) return json(e.status, { error: e.message });
      console.error('envio direto ao Blob', e);
      return json(400, { error: 'Não foi possível preparar o envio. Tente de novo.' });
    }
  };
}
