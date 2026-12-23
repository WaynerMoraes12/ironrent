import AsyncStorage from '@react-native-async-storage/async-storage';

import { attachFile, type UploadContext, type UploadKind } from '@/lib/upload';

import type {
  AdminReview,
  AdminCharge,
  AdminPayout,
  AdminPhoto,
  Balance,
  Booking,
  CalendarDay,
  City,
  Equipment,
  Lead,
  LeadInput,
  LeadKind,
  LeadStatus,
  Media,
  MediaKind,
  Message,
  OwnerProfile,
  Payout,
  Photo,
  PickedFile,
  Profile,
  Review,
  ReviewModerationView,
  SearchResult,
  SiteConfig,
  Term,
  Unread,
  User,
} from './types';

export const API_URL = (process.env.EXPO_PUBLIC_API_URL ?? 'http://localhost:8000').replace(/\/$/, '');
const TOKEN_KEY = 'ironrent.token';

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

let token: string | null = null;

export async function loadToken() {
  token = await AsyncStorage.getItem(TOKEN_KEY);
  return token;
}

export async function saveToken(value: string | null) {
  token = value;
  if (value) await AsyncStorage.setItem(TOKEN_KEY, value);
  else await AsyncStorage.removeItem(TOKEN_KEY);
}

/** Lê o token salvo (para baixar arquivos protegidos, como o CSV de contatos). */
export const currentToken = () => token;

export function mediaUrl(path: string) {
  return path.startsWith('http') ? path : `${API_URL}${path}`;
}

function messageFrom(body: unknown, status: number): string {
  const detail = (body as { detail?: unknown })?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail) && detail.length) {
    // Erros de validação do FastAPI
    const first = detail[0] as { msg?: string; loc?: string[] };
    const field = first.loc?.[first.loc.length - 1];
    return field ? `Campo "${field}": ${first.msg}` : (first.msg ?? 'Dados inválidos.');
  }
  if (status >= 500) return 'O servidor teve um problema. Tente de novo em instantes.';
  return 'Não foi possível concluir a operação.';
}

async function request<T>(method: string, path: string, body?: unknown, form?: FormData, extra?: Record<string, string>): Promise<T> {
  const headers: Record<string, string> = { ...extra };
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      method,
      headers,
      body: form ?? (body !== undefined ? JSON.stringify(body) : undefined),
    });
  } catch {
    throw new ApiError(0, `Sem conexão com o servidor (${API_URL}). Verifique se a API está rodando.`);
  }
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, messageFrom(data, res.status));
  return data as T;
}

const idem = (key?: string) => (key ? { 'Idempotency-Key': key } : undefined);

// Envio de arquivo: direto ao Blob no site quando a API pede (upload_mode), senão junto do formulário.
let uploadModeP: Promise<'multipart' | 'blob'> | null = null;
const uploadContext = (): UploadContext => ({
  mode: () =>
    (uploadModeP ??= request<SiteConfig>('GET', '/config')
      .then((c) => c.upload_mode)
      .catch((e) => {
        uploadModeP = null;
        throw e;
      })),
  userId: () => request<User>('GET', '/me').then((u) => u.id),
  authorization: token ? `Bearer ${token}` : null,
});

async function fileForm(file: PickedFile, kind: UploadKind, fields: Record<string, string> = {}): Promise<FormData> {
  const form = new FormData();
  for (const [k, v] of Object.entries(fields)) form.append(k, v);
  await attachFile(form, file, kind, uploadContext());
  return form;
}

const qs = (params: Record<string, string | number | undefined | null>) => {
  const entries = Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== '');
  return entries.length ? `?${entries.map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`).join('&')}` : '';
};

export interface EquipmentInput {
  name: string;
  category: string;
  description: string;
  declared_value_cents: number;
  daily_rate_cents: number;
  units: number;
  lat: number;
  lon: number;
  city: string;
  /** horas de uso incluídas em cada diária; padrão 8 */
  hours_per_day?: number;
  /** preço da hora além da franquia; sem valor, a diária dividida pelas horas */
  extra_hour_cents?: number | null;
}

export interface DamageInput {
  unit_index: number;
  pct_bps: number;
  description: string;
}

export const api = {
  // auth
  register: (email: string, name: string, password: string) =>
    request<{ token: string; user: User }>('POST', '/auth/register', { email, name, password }),
  login: (email: string, password: string) => request<{ token: string; user: User }>('POST', '/auth/login', { email, password }),
  me: () => request<User>('GET', '/auth/me'),
  updateProfile: (data: Profile) => request<User>('PATCH', '/me', data),
  forgotPassword: (email: string) => request<void>('POST', '/auth/forgot', { email }),
  resetPassword: (resetToken: string, password: string) => request<void>('POST', '/auth/reset', { token: resetToken, password }),
  withdrawals: () => request<Payout[]>('GET', '/me/withdrawals'),
  /** key: Idempotency-Key. Repetir o pedido com a mesma chave (rede caiu) não saca duas vezes. */
  withdraw: (amount_cents: number, key?: string) => request<Payout>('POST', '/me/withdrawals', { amount_cents }, undefined, idem(key)),

  // site
  config: () => request<SiteConfig>('GET', '/config'),
  sendLead: (data: LeadInput) => request<{ ok: true }>('POST', '/leads', data),
  confirmAlert: (t: string) => request<void>('POST', '/leads/confirm', { token: t }),
  cancelAlert: (t: string) => request<void>('POST', '/leads/unsubscribe', { token: t }),

  // catálogo
  cities: () => request<City[]>('GET', '/cities'),
  terms: () => request<Term>('GET', '/terms'),
  search: (p: {
    q?: string;
    lat?: number;
    lon?: number;
    start?: string;
    end?: string;
    size?: string;
    radius_km?: number;
    category?: string;
    max_rate_cents?: number;
    sort?: 'preco' | 'avaliacao';
  }) => request<SearchResult[]>('GET', `/search${qs(p)}`),
  categories: () => request<{ name: string; count: number }[]>('GET', '/categories'),
  equipment: (id: number) => request<Equipment>('GET', `/equipments/${id}`),
  calendar: (id: number, from: string, to: string) => request<CalendarDay[]>('GET', `/equipments/${id}/calendar${qs({ from, to })}`),

  // locador
  myEquipments: () => request<Equipment[]>('GET', '/equipments/mine'),
  createEquipment: (data: EquipmentInput) => request<Equipment>('POST', '/equipments', data),
  updateEquipment: (id: number, data: Partial<EquipmentInput>) => request<Equipment>('PATCH', `/equipments/${id}`, data),
  uploadMedia: async (id: number, kind: MediaKind, file: PickedFile) =>
    request<Media>('POST', `/equipments/${id}/media`, undefined, await fileForm(file, kind, { kind })),
  uploadPhoto: async (id: number, file: PickedFile) =>
    request<Photo>('POST', `/equipments/${id}/photos`, undefined, await fileForm(file, 'FOTO')),
  choosePhotoVersion: (id: number, photoId: number, use_treated: boolean) =>
    request<Photo>('PATCH', `/equipments/${id}/photos/${photoId}`, { use_treated }),
  deletePhoto: (id: number, photoId: number) => request<void>('DELETE', `/equipments/${id}/photos/${photoId}`),
  addWindow: (id: number, start_date: string, end_date: string) =>
    request<Equipment>('POST', `/equipments/${id}/windows`, { start_date, end_date }),
  deleteWindow: (id: number, windowId: number) => request<void>('DELETE', `/equipments/${id}/windows/${windowId}`),
  received: () => request<Booking[]>('GET', '/bookings/received'),
  balance: () => request<Balance>('GET', '/me/balance'),
  startBooking: (id: number, meter_start?: number | null) =>
    request<Booking>('POST', `/bookings/${id}/start`, meter_start == null ? undefined : { meter_start }),
  noShow: (id: number) => request<Booking>('POST', `/bookings/${id}/no-show`),
  registerReturn: (id: number, items: DamageInput[], returned_date?: string, meter_end?: number | null) =>
    request<Booking>('POST', `/bookings/${id}/return`, { items, returned_date, meter_end: meter_end ?? undefined }),
  uploadDamagePhoto: async (id: number, unitIndex: number, file: PickedFile) =>
    request<Booking>('POST', `/bookings/${id}/damage-photos`, undefined, await fileForm(file, 'FOTO', { unit_index: String(unitIndex) })),

  // cliente
  book: (equipment_id: number, start_date: string, end_date: string, units: number, term_version: string, key?: string) =>
    request<Booking>(
      'POST',
      '/bookings',
      { equipment_id, start_date, end_date, units, accept_terms: true, term_version },
      undefined,
      idem(key),
    ),
  pay: (id: number, method: 'PIX' | 'CARTAO', card_number?: string, key?: string) =>
    request<Booking>('POST', `/bookings/${id}/pay`, { method, card_number }, undefined, idem(key)),
  myBookings: () => request<Booking[]>('GET', '/bookings/mine'),
  booking: (id: number) => request<Booking>('GET', `/bookings/${id}`),
  cancel: (id: number) => request<Booking>('POST', `/bookings/${id}/cancel`),
  extend: (id: number, end_date: string, key?: string) =>
    request<Booking>('POST', `/bookings/${id}/extend`, { end_date }, undefined, idem(key)),
  acceptDamage: (id: number) => request<Booking>('POST', `/bookings/${id}/damage/accept`),
  contestDamage: (id: number, reason: string) => request<Booking>('POST', `/bookings/${id}/damage/contest`, { reason }),
  reportReturn: (id: number, reason: string) => request<Booking>('POST', `/bookings/${id}/report-return`, { reason }),
  contestCharge: (id: number, reason: string) => request<Booking>('POST', `/bookings/${id}/contest-charge`, { reason }),
  messages: (id: number) => request<Message[]>('GET', `/bookings/${id}/messages`),
  sendMessage: (id: number, body: string) => request<Message>('POST', `/bookings/${id}/messages`, { body }),
  unread: () => request<Unread>('GET', '/messages/unread'),
  review: (id: number, rating: number, comment: string) => request<Review>('POST', `/bookings/${id}/review`, { rating, comment }),
  replyReview: (reviewId: number, text: string) => request<Review>('POST', `/reviews/${reviewId}/reply`, { text }),
  equipmentReviews: (id: number) => request<Review[]>('GET', `/equipments/${id}/reviews`),
  ownerProfile: (id: number) => request<OwnerProfile>('GET', `/owners/${id}`),
  reportReview: (reviewId: number, reason: string) => request<Review>('POST', `/reviews/${reviewId}/report`, { reason }),
  hideReview: (reviewId: number, reason: string) => request<Review>('POST', `/admin/reviews/${reviewId}/hide`, { reason }),
  moderationReviews: (view: ReviewModerationView) => request<AdminReview[]>('GET', `/admin/reviews${qs({ view })}`),
  keepReview: (reviewId: number) => request<AdminReview>('POST', `/admin/reviews/${reviewId}/keep`),
  showReview: (reviewId: number) => request<AdminReview>('POST', `/admin/reviews/${reviewId}/show`),

  // admin
  adminQueue: (status = 'EM_ANALISE') => request<Equipment[]>('GET', `/admin/equipments${qs({ status })}`),
  /** photoIds: as fotos que o admin viu; as que chegarem depois vão para a fila de fotos */
  approve: (id: number, photoIds: number[]) => request<Equipment>('POST', `/admin/equipments/${id}/approve`, { photo_ids: photoIds }),
  pendingPhotos: () => request<AdminPhoto[]>('GET', '/admin/photos'),
  approvePhoto: (photoId: number) => request<Photo>('POST', `/admin/photos/${photoId}/approve`),
  rejectPhoto: (photoId: number, reason: string) => request<Photo>('POST', `/admin/photos/${photoId}/reject`, { reason }),
  resolveCharge: (id: number, uphold: boolean, returned_date?: string, meter_end?: number | null) =>
    request<Booking>('POST', `/admin/bookings/${id}/resolve-charge`, { uphold, returned_date, meter_end: meter_end ?? undefined }),
  reject: (id: number, reason: string) => request<Equipment>('POST', `/admin/equipments/${id}/reject`, { reason }),
  disputes: () => request<Booking[]>('GET', '/admin/disputes'),
  pendingCharges: () => request<AdminCharge[]>('GET', '/admin/charges'),
  waiveCharge: (id: number) => request<Booking>('POST', `/admin/charges/${id}/waive`),
  stuckPayouts: () => request<AdminPayout[]>('GET', '/admin/payouts'),
  settlePayout: (id: number, done: boolean, reason?: string) => request<Payout>('POST', `/admin/payouts/${id}/settle`, { done, reason }),
  leads: (p: { kind?: LeadKind; status?: LeadStatus }) => request<Lead[]>('GET', `/admin/leads${qs(p)}`),
  setLeadStatus: (id: number, status: LeadStatus) => request<Lead>('PATCH', `/admin/leads/${id}`, { status }),
  /** CSV dos contatos (com o token, pois a rota é da moderação) */
  leadsCsv: async (p: { kind?: LeadKind; status?: LeadStatus }) => {
    const res = await fetch(`${API_URL}/admin/leads.csv${qs(p)}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
    if (!res.ok) throw new ApiError(res.status, 'Não foi possível exportar os contatos.');
    return res.blob();
  },
  resolve: (id: number, items: { unit_index: number; pct_bps: number }[], returned_date?: string, meter_end?: number | null) =>
    request<Booking>('POST', `/admin/bookings/${id}/resolve`, { items, returned_date, meter_end: meter_end ?? undefined }),
};
