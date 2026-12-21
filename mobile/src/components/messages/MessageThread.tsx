import { useFocusEffect } from 'expo-router';
import { useCallback, useRef, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { api } from '@/api/client';
import type { Booking, Message } from '@/api/types';
import { Button, Card, ErrorText, Field, T } from '@/components/ui';
import { messageTime } from '@/lib/messages';
import { colors, fonts, radius, space } from '@/theme';

const POLL_MS = 15_000;
const PAID = ['PAGA', 'EM_ANDAMENTO', 'DEVOLVIDA', 'EM_DISPUTA', 'CONCLUIDA'];

/** Conversa da locação entre cliente e locador. Atualiza sozinha enquanto a tela está aberta. */
export function MessageThread({ booking: b, viewer }: { booking: Booking; viewer: 'customer' | 'owner' | 'admin' }) {
  const [items, setItems] = useState<Message[] | null>(null);
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const alive = useRef(true);

  const load = useCallback(() => {
    api
      .messages(b.id)
      .then((m) => alive.current && setItems(m))
      .catch((e) => alive.current && setError((e as Error).message));
  }, [b.id]);

  useFocusEffect(
    useCallback(() => {
      alive.current = true;
      load();
      const timer = setInterval(load, POLL_MS);
      return () => {
        alive.current = false;
        clearInterval(timer);
      };
    }, [load]),
  );

  async function send() {
    setBusy(true);
    setError(null);
    try {
      const m = await api.sendMessage(b.id, text.trim());
      setItems((prev) => [...(prev ?? []), m]);
      setText('');
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const other = viewer === 'owner' ? 'o cliente' : 'o locador';
  const closed = b.status === 'EXPIRADA';
  const paid = PAID.includes(b.status);
  return (
    <Card title={viewer === 'admin' ? 'Conversa entre as partes' : `Conversa com ${other}`}>
      <View style={{ gap: space(3) }}>
        {items === null ? null : items.length ? (
          <View style={styles.list} accessibilityRole="list">
            {items.map((m) => (
              <View key={m.id} style={[styles.bubble, m.mine ? styles.mine : styles.theirs]}>
                {m.mine ? null : <Text style={styles.sender}>{m.sender_name}</Text>}
                <Text style={styles.body} selectable>
                  {m.body}
                </Text>
                <Text style={styles.time}>
                  {messageTime(m.created_at)}
                  {m.mine && m.read_at ? ', lida' : ''}
                </Text>
              </View>
            ))}
          </View>
        ) : (
          <T v="small">
            {viewer === 'customer'
              ? 'Combine com o locador o endereço da obra, o horário da entrega e quem descarrega a máquina.'
              : viewer === 'owner'
                ? 'Combine com o cliente o endereço da obra, o horário da entrega e quem descarrega a máquina.'
                : 'Nenhuma mensagem nesta locação.'}
          </T>
        )}
        {viewer === 'admin' || closed ? null : (
          <>
            {!paid ? (
              <T v="tiny">Telefone, e-mail e link de WhatsApp aparecem depois do pagamento; até lá, ficam escondidos na conversa.</T>
            ) : null}
            <Field
              label="Mensagem"
              value={text}
              onChangeText={setText}
              multiline
              maxLength={2000}
              placeholder={`Escreva para ${other}`}
            />
            <ErrorText error={error} />
            <Button label="Enviar mensagem" variant="secondary" onPress={send} loading={busy} disabled={!text.trim()} />
          </>
        )}
      </View>
    </Card>
  );
}

const styles = StyleSheet.create({
  list: { gap: space(2.5) },
  bubble: { maxWidth: '85%', gap: space(1), paddingVertical: space(2.5), paddingHorizontal: space(3.5), borderRadius: radius.lg },
  mine: { alignSelf: 'flex-end', backgroundColor: colors.terracotaClara, borderBottomRightRadius: 4 },
  theirs: { alignSelf: 'flex-start', backgroundColor: colors.areia, borderBottomLeftRadius: 4 },
  sender: { fontFamily: fonts.bold, fontSize: 12, color: colors.terracota },
  body: { fontFamily: fonts.regular, fontSize: 15, lineHeight: 21, color: colors.carvao },
  time: { fontFamily: fonts.medium, fontSize: 11, color: colors.apagado, alignSelf: 'flex-end' },
});
