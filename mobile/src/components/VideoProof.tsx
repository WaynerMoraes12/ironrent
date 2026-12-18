import { useVideoPlayer, VideoView } from 'expo-video';
import { StyleSheet, View } from 'react-native';

import { mediaUrl } from '@/api/client';
import { colors, radius } from '@/theme';

/** Vídeo de verificação enviado pelo locador. */
export function VideoProof({ url }: { url: string }) {
  const player = useVideoPlayer(mediaUrl(url));
  return (
    <View style={styles.frame}>
      <VideoView player={player} style={styles.video} nativeControls contentFit="contain" />
    </View>
  );
}

const styles = StyleSheet.create({
  frame: { borderRadius: radius.md, overflow: 'hidden', backgroundColor: colors.carvao, aspectRatio: 16 / 9 },
  video: { width: '100%', height: '100%' },
});
