import * as DocumentPicker from 'expo-document-picker';
import * as ImagePicker from 'expo-image-picker';

import type { PickedFile } from '@/api/types';

const extFromMime = (mime: string, fallback: string) => {
  const sub = mime.split('/')[1];
  return sub ? sub.replace('quicktime', 'mov').replace('jpeg', 'jpg') : fallback;
};

function fromAsset(asset: ImagePicker.ImagePickerAsset, kind: 'video' | 'foto'): PickedFile {
  const mimeType = asset.mimeType ?? (kind === 'video' ? 'video/mp4' : 'image/jpeg');
  const name = asset.fileName ?? asset.file?.name ?? `${kind}.${extFromMime(mimeType, kind === 'video' ? 'mp4' : 'jpg')}`;
  return { uri: asset.uri, name, mimeType, file: asset.file };
}

/** Vídeo da galeria (ou do gravador, no celular). Devolve null se a pessoa desistir. */
export async function pickVideo(): Promise<PickedFile | null> {
  const res = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ['videos'], quality: 1 });
  return res.canceled || !res.assets.length ? null : fromAsset(res.assets[0], 'video');
}

export async function pickPhoto(): Promise<PickedFile | null> {
  // quality 1: a foto chega como saiu da câmera (o servidor trata e guarda a original)
  const res = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ['images'], quality: 1 });
  return res.canceled || !res.assets.length ? null : fromAsset(res.assets[0], 'foto');
}

/** Nota fiscal, documento do equipamento etc.: PDF ou imagem. */
export async function pickDocument(): Promise<PickedFile | null> {
  const res = await DocumentPicker.getDocumentAsync({ type: ['application/pdf', 'image/jpeg', 'image/png'], copyToCacheDirectory: true });
  if (res.canceled || !res.assets.length) return null;
  const a = res.assets[0];
  return { uri: a.uri, name: a.name, mimeType: a.mimeType ?? 'application/pdf', file: a.file };
}
