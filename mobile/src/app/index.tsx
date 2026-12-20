import { Redirect } from 'expo-router';
import { Platform } from 'react-native';

import { Landing } from '@/components/site/Landing';

/** No site, a página inicial; no app, o início é a busca. */
export default function Index() {
  if (Platform.OS !== 'web') return <Redirect href="/buscar" />;
  return <Landing />;
}
