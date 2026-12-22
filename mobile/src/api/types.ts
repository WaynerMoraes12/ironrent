// Espelha os schemas da API (backend/app/schemas.py).

export type SizeClass = 'PEQUENO' | 'MEDIO' | 'GRANDE';
export type EquipmentStatus = 'EM_ANALISE' | 'APROVADO' | 'REPROVADO';
export type BookingStatus = 'PRE_RESERVADA' | 'PAGA' | 'EM_ANDAMENTO' | 'DEVOLVIDA' | 'EM_DISPUTA' | 'CONCLUIDA' | 'CANCELADA' | 'EXPIRADA';
export type DamageStatus = 'NENHUM' | 'PENDENTE' | 'ACEITO' | 'CONTESTADO' | 'DECIDIDO';
export type MediaKind = 'VIDEO' | 'DOCUMENTO';
/** FUNDO_BRANCO: fundo trocado e luz/cor ajustadas. AJUSTADA: só luz/cor (recorte não ficou confiável). */
export type PhotoTreatment = 'FUNDO_BRANCO' | 'AJUSTADA';
/** Foto nova de anúncio aprovado só aparece para clientes depois da moderação. */
export type PhotoReview = 'PENDENTE' | 'APROVADA' | 'RECUSADA';
/** Contestação de cobrança lançada pelo locador (não comparecimento, diárias extras). */
export type ChargeContest = 'ABERTA' | 'MANTIDA' | 'REVERTIDA' | 'ENCERRADA';

export interface User {
  id: number;
  email: string;
  name: string;
  is_admin: boolean;
  phone: string | null;
  cpf_cnpj: string | null;
  pix_key: string | null;
  pix_key_type: 'CPF' | 'CNPJ' | 'EMAIL' | 'PHONE' | 'EVP' | null;
}

export interface Profile {
  name?: string;
  phone?: string | null;
  cpf_cnpj?: string | null;
  pix_key?: string | null;
  pix_key_type?: User['pix_key_type'];
  /** Obrigatória quando a chave Pix muda. */
  current_password?: string;
}

/** Configuração pública da operação (GET /config). */
export interface SiteConfig {
  tiers: { name: SizeClass; max_value_cents: number | null; fee_bps: number }[];
  demo: boolean;
  /** Só fora de produção: a senha das contas de exemplo, para a dica na tela de entrar. */
  demo_login: { password: string } | null;
  payments: 'simulated' | 'asaas';
  test_payments: boolean;
  upload_mode: 'multipart' | 'blob';
  whatsapp: string | null;
  company: { name: string | null; cnpj: string | null; contact_email: string | null; dpo_email: string | null };
}

export type LeadKind = 'ALERTA' | 'LOCADOR' | 'CONTATO';
export type LeadStatus = 'NOVO' | 'EM_CONTATO' | 'CONVERTIDO' | 'DESCARTADO';

export interface LeadInput {
  kind: LeadKind;
  name: string;
  email: string;
  phone?: string | null;
  city?: string | null;
  lat?: number | null;
  lon?: number | null;
  machine?: string | null;
  message?: string;
  source: string;
  consent: boolean;
  website?: string;
}

export interface Lead {
  id: number;
  kind: LeadKind;
  name: string;
  email: string;
  phone: string | null;
  city: string | null;
  machine: string | null;
  message: string;
  source: string;
  status: LeadStatus;
  created_at: string;
  notified_at: string | null;
}

export interface ChargeRequest {
  id: number;
  kind: 'DIARIAS_EXTRAS' | 'HORAS_EXTRAS' | 'DANO' | 'PRORROGACAO';
  amount_cents: number;
  status: 'PENDENTE' | 'PAGA' | 'CANCELADA' | 'EXPIRADA' | 'ESTORNADA';
  payment_url: string | null;
  /** prorrogação: a nova data de devolução */
  extend_to?: string | null;
  /** prorrogação: prazo para pagar antes de os dias voltarem a ficar livres */
  expires_at?: string | null;
}

export interface Payout {
  id: number;
  kind: 'SAQUE' | 'MULTA';
  amount_cents: number;
  status: 'AGUARDANDO_CHAVE' | 'FILA' | 'PENDENTE' | 'CONCLUIDO' | 'FALHOU';
  pix_key: string | null;
  fail_reason: string | null;
  booking_id: number | null;
  created_at: string;
  done_at: string | null;
}

/** Moderação: transferência parada, com quem recebe. */
export interface AdminPayout extends Payout {
  user_email: string;
  user_name: string;
}

/** Moderação: cobrança depois da locação que o cliente ainda não pagou. */
export interface AdminCharge {
  id: number;
  booking_id: number;
  kind: 'DIARIAS_EXTRAS' | 'DANO';
  amount_cents: number;
  status: string;
  created_at: string;
}

export interface Media {
  id: number;
  kind: MediaKind;
  original_name: string;
  url: string;
}

export interface Photo {
  id: number;
  /** a versão que o locador escolheu mostrar */
  url: string;
  original_url: string;
  treated_url: string;
  treatment: PhotoTreatment;
  use_treated: boolean;
  review_status: PhotoReview;
  review_reason: string | null;
  /** foto de terceiros (as de demonstração): "Autor (licença), via Wikimedia Commons" */
  credit?: string | null;
  credit_url?: string | null;
}

export interface AdminPhoto {
  equipment_id: number;
  equipment_name: string;
  owner_name: string;
  photo: Photo;
}

export interface Window {
  id: number;
  start_date: string;
  end_date: string;
}

export interface Equipment {
  id: number;
  owner_id: number;
  owner_name: string;
  name: string;
  category: string;
  description: string;
  declared_value_cents: number;
  daily_rate_cents: number;
  units: number;
  lat: number;
  lon: number;
  city: string;
  status: EquipmentStatus;
  rejection_reason: string | null;
  verification_code: string | null;
  size_class: SizeClass;
  fee_bps: number;
  media: Media[];
  photos: Photo[];
  windows: Window[];
  /** média das avaliações visíveis (uma casa); null sem avaliação */
  rating_avg: number | null;
  rating_count: number;
  /** horas de uso incluídas em cada diária (horímetro) */
  hours_per_day: number;
  /** preço da hora além da franquia */
  extra_hour_cents: number;
}

export interface SearchResult extends Equipment {
  distance_km: number | null;
  free_units_in_range: number | null;
}

export interface CalendarDay {
  date: string;
  free_units: number;
}

export interface DamageItem {
  unit_index: number;
  pct_bps: number;
  description: string;
  photo_url: string | null;
}

export interface Booking {
  id: number;
  equipment_id: number;
  equipment_name: string;
  equipment_city: string;
  owner_id: number;
  owner_name: string;
  customer_id: number;
  customer_name: string;
  start_date: string;
  end_date: string;
  days: number;
  units: number;
  status: BookingStatus;
  daily_rate_cents: number;
  declared_value_cents: number;
  size_class: SizeClass;
  fee_bps: number;
  subtotal_cents: number;
  fee_cents: number;
  payout_cents: number;
  term_version: string;
  term_accepted_at: string;
  expires_at: string | null;
  started_at: string | null;
  returned_date: string | null;
  extra_days: number;
  extra_subtotal_cents: number;
  cancelled_by: string | null;
  damage_status: DamageStatus;
  damage_amount_cents: number;
  dispute_reason: string | null;
  /** prazo para o cliente contestar a cobrança do locador; null = nada a contestar */
  charge_contest_until: string | null;
  charge_contest: ChargeContest | null;
  charge_contest_reason: string | null;
  unused_days: number;
  unused_refund_cents: number;
  owner_penalty_cents: number;
  /** quanto da multa já chegou ao cliente; o resto espera o saldo do locador */
  owner_penalty_paid_cents: number;
  /** o que o locador recebe de fato, depois de reembolsos e multa */
  owner_net_cents: number;
  /** taxa da plataforma somada no extrato (reserva, prorrogações, horas extras, devoluções) */
  fee_total_cents: number;
  damage_items: DamageItem[];
  created_at: string;
  /** página de pagamento do gateway, enquanto a pré-reserva espera o pagamento */
  payment_url: string | null;
  /** cobranças depois da reserva (diárias extras, dano), pagas por link */
  charge_requests: ChargeRequest[];
  /** telefones das duas partes, só depois do pagamento */
  owner_phone: string | null;
  customer_phone: string | null;
  /** a avaliação do cliente, se já fez */
  review: Review | null;
  /** até quando o cliente pode avaliar; null = ainda não (ou nunca) */
  review_until: string | null;
  /** política de cancelamento: até esta data, de graça; até cancel_half_until, metade; depois, tudo (máx. 1 semana) */
  cancel_free_until: string;
  cancel_half_until: string;
  /** quanto ficou com o locador no cancelamento, e quanto já voltou porque as datas foram alugadas de novo */
  cancel_fee_cents: number;
  cancel_fee_refunded_cents: number;
  /** horímetro: franquia por diária, preço da hora extra, leituras (em horas) e excedente */
  hours_per_day: number;
  extra_hour_cents: number;
  meter_start: number | null;
  meter_end: number | null;
  extra_hours: number;
  extra_hours_cents: number;
  /** dias somados por prorrogações pagas */
  extended_days: number;
}

export interface Review {
  id: number;
  booking_id: number;
  equipment_id: number;
  equipment_name: string;
  rating: number;
  comment: string;
  /** primeiro nome e inicial do sobrenome */
  author_name: string;
  owner_reply: string | null;
  owner_reply_at: string | null;
  /** escondida pela moderação: só as partes ainda a veem, na locação */
  hidden: boolean;
  created_at: string;
}

/** O que a moderação vê de uma avaliação: quem foi avaliado, a denúncia e por que foi escondida. */
export interface AdminReview extends Review {
  owner_id: number;
  owner_name: string;
  hidden_reason: string | null;
  reported_at: string | null;
  report_reason: string | null;
  report_closed_at: string | null;
}

export type ReviewModerationView = 'denunciadas' | 'recentes' | 'escondidas';

export interface Message {
  id: number;
  mine: boolean;
  sender_name: string;
  body: string;
  /** telefone/e-mail escondidos porque a locação ainda não foi paga */
  masked: boolean;
  read_at: string | null;
  created_at: string;
}

export interface Unread {
  total: number;
  bookings: { booking_id: number; count: number }[];
}

export interface OwnerProfile {
  id: number;
  name: string;
  member_since: string;
  cities: string[];
  rating_avg: number | null;
  rating_count: number;
  completed_rentals: number;
  equipments: Equipment[];
  reviews: Review[];
}

export interface Balance {
  pending_cents: number;
  available_cents: number;
}

export interface City {
  name: string;
  uf: string;
  lat: number;
  lon: number;
}

export interface Term {
  version: string;
  text: string;
}

export interface PickedFile {
  uri: string;
  name: string;
  mimeType: string;
  file?: File; // só na web
}
