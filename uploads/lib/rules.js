/**
 * Quem pode enviar o quê direto ao Blob. Mesmas regras da API (backend/app/config.py, upload_rules;
 * backend/app/services/media.py, _INCOMING): a API confere de novo quando recebe o caminho.
 */

const MB = 1024 * 1024;

export const RULES = {
  VIDEO: {
    maxBytes: 200 * MB,
    extensions: new Set(['.mp4', '.mov', '.webm', '.m4v']),
    contentTypes: ['video/mp4', 'video/quicktime', 'video/webm', 'video/x-m4v'],
  },
  DOCUMENTO: {
    maxBytes: 20 * MB,
    extensions: new Set(['.pdf', '.jpg', '.jpeg', '.png']),
    contentTypes: ['application/pdf', 'image/jpeg', 'image/png'],
  },
  FOTO: {
    maxBytes: 10 * MB,
    extensions: new Set(['.jpg', '.jpeg', '.png', '.webp', '.heic', '.heif']),
    contentTypes: ['image/jpeg', 'image/png', 'image/webp', 'image/heic', 'image/heif'],
  },
};

const INCOMING = /^incoming\/(\d+)\/[0-9a-fA-F-]{32,36}(\.[a-z0-9]{2,5})$/;

export class UploadError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

/**
 * Confere o login perguntando à própria API (POST /uploads/authorize), que também recusa sessão
 * encerrada (troca de senha) e conta no limite de envios do usuário. Devolve o id do usuário.
 * fetchMe(authorization) → { status, json() }.
 */
export async function authorize(authorization, fetchMe) {
  if (!authorization || !/^Bearer \S+$/.test(authorization)) throw new UploadError(401, 'Entre na sua conta para enviar arquivos.');
  let res;
  try {
    res = await fetchMe(authorization);
  } catch {
    throw new UploadError(503, 'Não foi possível conferir seu login agora. Tente de novo em instantes.');
  }
  if (res.status === 401 || res.status === 403) throw new UploadError(401, 'Sua sessão terminou. Entre de novo para enviar arquivos.');
  if (res.status === 429) throw new UploadError(429, 'Muitos envios em pouco tempo. Espere um minuto e tente de novo.');
  if (res.status !== 200) throw new UploadError(503, 'Não foi possível conferir seu login agora. Tente de novo em instantes.');
  const me = await res.json();
  if (!Number.isInteger(me?.id)) throw new UploadError(503, 'Não foi possível conferir seu login agora. Tente de novo em instantes.');
  return me.id;
}

/** Opções do token de envio para este caminho e categoria, ou UploadError (403 caminho, 422 tipo). */
export function tokenOptions(pathname, clientPayload, userId) {
  const m = INCOMING.exec(pathname);
  if (!m || Number(m[1]) !== userId) throw new UploadError(403, 'Caminho de envio inválido. Envie o arquivo de novo.');
  let kind;
  try {
    kind = JSON.parse(clientPayload ?? '')?.kind;
  } catch {
    throw new UploadError(422, 'Diga se o arquivo é VIDEO, DOCUMENTO ou FOTO.');
  }
  const rule = Object.hasOwn(RULES, kind) ? RULES[kind] : null;
  if (!rule) throw new UploadError(422, 'Diga se o arquivo é VIDEO, DOCUMENTO ou FOTO.');
  if (!rule.extensions.has(m[2])) {
    throw new UploadError(422, `Formato ${m[2]} não aceito para ${kind}. Aceitos: ${[...rule.extensions].sort().join(', ')}.`);
  }
  return {
    allowedContentTypes: rule.contentTypes,
    maximumSizeInBytes: rule.maxBytes,
    addRandomSuffix: false,
    allowOverwrite: false,
    tokenPayload: JSON.stringify({ userId, kind }),
  };
}
