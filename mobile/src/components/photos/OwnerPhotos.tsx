import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { api } from '@/api/client';
import type { Equipment, Photo } from '@/api/types';
import { Badge, Button, Choice, Notice, T } from '@/components/ui';
import { pickPhoto } from '@/lib/pick';
import { colors, radius, space } from '@/theme';

import { PhotoPair } from './PhotoPair';

const MAX_PHOTOS = 8; // o servidor também limita

type Version = 'tratada' | 'original';

/** Fotos do anúncio no painel do locador: envio, antes e depois, escolha da versão e remoção. */
export function OwnerPhotos({ eq, onChange }: { eq: Equipment; onChange: (eq: Equipment) => void }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ tone: 'ok' | 'bad' | 'warn'; text: string } | null>(null);

  async function run(key: string, action: () => Promise<string | null>) {
    setBusy(key);
    setFeedback(null);
    try {
      const message = await action();
      onChange(await api.equipment(eq.id));
      if (message) setFeedback({ tone: message.startsWith('Não deu') ? 'warn' : 'ok', text: message });
    } catch (e) {
      setFeedback({ tone: 'bad', text: (e as Error).message });
    } finally {
      setBusy(null);
    }
  }

  async function send() {
    const file = await pickPhoto();
    if (!file) return;
    await run('upload', async () => {
      const p = await api.uploadPhoto(eq.id, file);
      return p.treatment === 'FUNDO_BRANCO'
        ? 'Foto tratada: o fundo virou branco e a luz e a cor foram ajustadas. Compare abaixo e escolha qual versão os clientes veem.'
        : 'Não deu para separar a máquina do fundo com segurança, então a foto ficou só com luz e cor ajustadas. Fotografe a máquina inteira, com espaço em volta, para ter o fundo branco.';
    });
  }

  const choose = (p: Photo, v: Version) =>
    run(`photo-${p.id}`, async () => {
      await api.choosePhotoVersion(eq.id, p.id, v === 'tratada');
      return null;
    });

  const remove = (p: Photo) =>
    run(`photo-${p.id}`, async () => {
      await api.deletePhoto(eq.id, p.id);
      return 'Foto removida.';
    });

  const full = eq.photos.length >= MAX_PHOTOS;

  return (
    <View style={{ gap: space(3) }}>
      <T v="heading">Fotos do anúncio</T>
      <T v="small">
        Fotografe a máquina inteira, de dia. O IronRent troca o fundo por branco e ajusta a luz e a cor da foto toda, sem retocar a máquina: riscos e
        desgaste continuam aparecendo. A original fica guardada e o cliente pode vê-la. A primeira foto é a capa na busca.
      </T>
      <T v="small">
        {eq.photos.length} de {MAX_PHOTOS} fotos.
      </T>

      {eq.photos.map((p, i) => (
        <View key={p.id} style={styles.card}>
          <View style={styles.badges}>
            {i === 0 ? <Badge label="Capa" tone="brand" /> : null}
            {p.review_status === 'PENDENTE' ? <Badge label="Aguardando moderação" tone="warn" /> : null}
            {p.review_status === 'RECUSADA' ? <Badge label="Recusada pela moderação" tone="bad" /> : null}
          </View>
          {p.review_status === 'PENDENTE' ? (
            <T v="small">Os clientes veem esta foto depois que a moderação conferir que é a mesma máquina.</T>
          ) : null}
          {p.review_status === 'RECUSADA' ? (
            <Notice tone="bad" title="Esta foto não aparece para os clientes">
              {`${p.review_reason ?? ''} Remova e envie outra.`}
            </Notice>
          ) : null}
          <PhotoPair photo={p} />
          <View style={styles.controls}>
            <View style={{ flexGrow: 1 }}>
              <Choice<Version>
                label="Os clientes veem"
                options={[
                  { value: 'tratada', label: 'Tratada' },
                  { value: 'original', label: 'Original' },
                ]}
                value={p.use_treated ? 'tratada' : 'original'}
                onChange={(v) => choose(p, v)}
              />
            </View>
            <Button label="Remover foto" variant="ghost" onPress={() => remove(p)} loading={busy === `photo-${p.id}`} disabled={busy !== null} />
          </View>
        </View>
      ))}

      <Button
        label={full ? `Limite de ${MAX_PHOTOS} fotos` : eq.photos.length ? 'Enviar outra foto' : 'Enviar foto'}
        variant="secondary"
        onPress={send}
        loading={busy === 'upload'}
        disabled={busy !== null || full}
        accessibilityHint="Abre a galeria. O tratamento leva alguns segundos."
      />
      {busy === 'upload' ? <T v="small">Tratando a foto…</T> : null}
      {feedback ? <Notice tone={feedback.tone}>{feedback.text}</Notice> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    gap: space(3),
    padding: space(3),
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.linha,
    backgroundColor: colors.superficie,
  },
  controls: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'flex-end', gap: space(3) },
  badges: { flexDirection: 'row', flexWrap: 'wrap', gap: space(2) },
});
