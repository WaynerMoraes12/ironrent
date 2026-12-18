# Sistema Mobile de Controle de Empréstimo de Equipamentos (Expo React Native)

Projeto simples, sem custo, para um time de 5 pessoas, entregue em até 2 meses. App mobile (Android/iOS) com **cadastro de equipamentos**, **empréstimo/devolução** e **histórico**, rodando **local-first** com **SQLite** (offline). Pode futuramente sincronizar com API, mas **não é necessário** para a entrega.

---

## 1) Como rodar (passo a passo)

1. **Pré-requisitos**: Node LTS, Git, app **Expo Go** no celular.
2. **Criar o projeto** (ou use estes arquivos sobre um projeto Expo existente):
   ```bash
   npx create-expo-app emprestimos-mobile --template blank@latest
   cd emprestimos-mobile
   npm i @react-navigation/native @react-navigation/native-stack react-native-safe-area-context react-native-screens expo-sqlite expo-status-bar
   ```
3. **Habilitar Android/iOS** (opcional para build local): nada extra — com Expo Go já funciona.
4. **Substitua/adicione** os arquivos conforme abaixo.
5. **Rodar**:
   ```bash
   npm start
   ```
   Abra o app **Expo Go** e escaneie o QR Code.

---

## 2) Estrutura de pastas
```
emprestimos-mobile/
├─ App.tsx
├─ package.json
├─ tsconfig.json (opcional se usar TS)
├─ src/
│  ├─ navigation/
│  │  └─ index.tsx
│  ├─ db/
│  │  ├─ db.ts
│  │  └─ schema.ts
│  ├─ services/
│  │  └─ equipment.ts
│  ├─ screens/
│  │  ├─ HomeScreen.tsx
│  │  ├─ EquipmentFormScreen.tsx
│  │  ├─ LoanScreen.tsx
│  │  └─ HistoryScreen.tsx
│  ├─ components/
│  │  └─ EquipmentItem.tsx
│  └─ types.ts
└─ README.md
```

---

## 3) package.json (trecho relevante)
```json
{
  "name": "emprestimos-mobile",
  "version": "1.0.0",
  "main": "expo-router/entry",
  "private": true,
  "scripts": {
    "start": "expo start",
    "android": "expo run:android",
    "ios": "expo run:ios",
    "web": "expo start --web"
  },
  "dependencies": {
    "expo": "^51.0.0",
    "expo-sqlite": "~14.0.0",
    "expo-status-bar": "~1.12.1",
    "react": "18.2.0",
    "react-native": "0.74.0",
    "@react-navigation/native": "^6.1.9",
    "@react-navigation/native-stack": "^6.9.17",
    "react-native-safe-area-context": "^4.10.5",
    "react-native-screens": "^3.31.1"
  }
}
```
> **Observação**: versões aproximadas. Se o Expo sugerir versões diferentes ao instalar, aceite as propostas.

---

## 4) App.tsx
```tsx
import { NavigationContainer } from '@react-navigation/native';
import { StatusBar } from 'expo-status-bar';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import RootNavigator from './src/navigation';
import { useEffect } from 'react';
import { initDB } from './src/db/db';

export default function App() {
  useEffect(() => {
    initDB();
  }, []);

  return (
    <SafeAreaProvider>
      <NavigationContainer>
        <RootNavigator />
        <StatusBar style="auto" />
      </NavigationContainer>
    </SafeAreaProvider>
  );
}
```

---

## 5) src/navigation/index.tsx
```tsx
import { createNativeStackNavigator } from '@react-navigation/native-stack';
import HomeScreen from '../screens/HomeScreen';
import EquipmentFormScreen from '../screens/EquipmentFormScreen';
import LoanScreen from '../screens/LoanScreen';
import HistoryScreen from '../screens/HistoryScreen';

export type RootStackParamList = {
  Home: undefined;
  EquipmentForm: { id?: number } | undefined;
  Loan: { id: number };
  History: undefined;
};

const Stack = createNativeStackNavigator<RootStackParamList>();

export default function RootNavigator() {
  return (
    <Stack.Navigator>
      <Stack.Screen name="Home" component={HomeScreen} options={{ title: 'Equipamentos' }} />
      <Stack.Screen name="EquipmentForm" component={EquipmentFormScreen} options={{ title: 'Cadastro' }} />
      <Stack.Screen name="Loan" component={LoanScreen} options={{ title: 'Empréstimo/Devolução' }} />
      <Stack.Screen name="History" component={HistoryScreen} options={{ title: 'Histórico' }} />
    </Stack.Navigator>
  );
}
```

---

## 6) src/db/schema.ts
```ts
export const CREATE_EQUIPMENTS = `
CREATE TABLE IF NOT EXISTS equipments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  tag TEXT UNIQUE,
  status TEXT NOT NULL DEFAULT 'disponivel',
  created_at TEXT DEFAULT (datetime('now'))
);`;

export const CREATE_LOANS = `
CREATE TABLE IF NOT EXISTS loans (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  equipment_id INTEGER NOT NULL,
  borrower TEXT NOT NULL,
  loan_date TEXT DEFAULT (datetime('now')),
  return_date TEXT,
  FOREIGN KEY(equipment_id) REFERENCES equipments(id)
);`;
```

---

## 7) src/db/db.ts
```ts
import * as SQLite from 'expo-sqlite';
import { CREATE_EQUIPMENTS, CREATE_LOANS } from './schema';

let db: SQLite.SQLiteDatabase | null = null;

export function getDB() {
  if (!db) db = SQLite.openDatabase('emprestimos.db');
  return db;
}

export function initDB() {
  const database = getDB();
  database.transaction(tx => {
    tx.executeSql(CREATE_EQUIPMENTS);
    tx.executeSql(CREATE_LOANS);
  });
}

export function query<T = unknown>(sql: string, params: any[] = []): Promise<T[]> {
  const database = getDB();
  return new Promise((resolve, reject) => {
    database.readTransaction(tx => {
      tx.executeSql(
        sql,
        params,
        (_, { rows }) => resolve(rows._array as T[]),
        (_, err) => {
          reject(err);
          return false;
        }
      );
    });
  });
}

export function execute(sql: string, params: any[] = []): Promise<void> {
  const database = getDB();
  return new Promise((resolve, reject) => {
    database.transaction(tx => {
      tx.executeSql(
        sql,
        params,
        () => resolve(),
        (_, err) => {
          reject(err);
          return false;
        }
      );
    });
  });
}
```

---

## 8) src/types.ts
```ts
export type Equipment = {
  id?: number;
  name: string;
  tag?: string;
  status?: 'disponivel' | 'emprestado';
  created_at?: string;
};

export type Loan = {
  id?: number;
  equipment_id: number;
  borrower: string;
  loan_date?: string;
  return_date?: string | null;
};
```

---

## 9) src/services/equipment.ts
```ts
import { execute, query } from '../db/db';
import { Equipment, Loan } from '../types';

export async function listEquipments(search = '') {
  const like = `%${search}%`;
  return query<Equipment>(
    `SELECT * FROM equipments WHERE name LIKE ? OR ifnull(tag,'') LIKE ? ORDER BY created_at DESC`,
    [like, like]
  );
}

export async function getEquipment(id: number) {
  const rows = await query<Equipment>(`SELECT * FROM equipments WHERE id = ?`, [id]);
  return rows[0];
}

export async function upsertEquipment(e: Equipment) {
  if (e.id) {
    await execute(`UPDATE equipments SET name = ?, tag = ? WHERE id = ?`, [e.name, e.tag ?? null, e.id]);
    return e.id;
  } else {
    await execute(`INSERT INTO equipments (name, tag) VALUES (?, ?)`, [e.name, e.tag ?? null]);
    const row = await query<{ id: number }>(`SELECT last_insert_rowid() as id`);
    return row[0].id;
  }
}

export async function deleteEquipment(id: number) {
  await execute(`DELETE FROM loans WHERE equipment_id = ?`, [id]);
  await execute(`DELETE FROM equipments WHERE id = ?`, [id]);
}

export async function createLoan(l: Loan) {
  await execute(`UPDATE equipments SET status = 'emprestado' WHERE id = ?`, [l.equipment_id]);
  await execute(`INSERT INTO loans (equipment_id, borrower) VALUES (?, ?)`, [l.equipment_id, l.borrower]);
}

export async function returnLoan(equipment_id: number) {
  await execute(`UPDATE equipments SET status = 'disponivel' WHERE id = ?`, [equipment_id]);
  await execute(
    `UPDATE loans SET return_date = datetime('now') WHERE equipment_id = ? AND return_date IS NULL`,
    [equipment_id]
  );
}

export async function listOpenLoans() {
  return query<Loan & { name: string; tag: string }>(
    `SELECT l.*, e.name, e.tag FROM loans l JOIN equipments e ON e.id = l.equipment_id WHERE l.return_date IS NULL ORDER BY l.loan_date DESC`
  );
}

export async function listHistory() {
  return query<Loan & { name: string; tag: string }>(
    `SELECT l.*, e.name, e.tag FROM loans l JOIN equipments e ON e.id = l.equipment_id ORDER BY l.loan_date DESC`
  );
}
```

---

## 10) src/components/EquipmentItem.tsx
```tsx
import { View, Text, Pressable } from 'react-native';

export default function EquipmentItem({ name, tag, status, onPress }: {
  name: string; tag?: string; status?: string; onPress?: () => void;
}) {
  return (
    <Pressable onPress={onPress} style={{ padding: 12, borderBottomWidth: 1, borderColor: '#eee' }}>
      <View style={{ flexDirection: 'row', justifyContent: 'space-between' }}>
        <View>
          <Text style={{ fontSize: 16, fontWeight: '600' }}>{name}</Text>
          {!!tag && <Text style={{ fontSize: 12, opacity: 0.7 }}>Tag: {tag}</Text>}
        </View>
        <View>
          <Text style={{ fontSize: 12, color: status === 'emprestado' ? 'tomato' : 'green' }}>
            {status === 'emprestado' ? 'Emprestado' : 'Disponível'}
          </Text>
        </View>
      </View>
    </Pressable>
  );
}
```

---

## 11) src/screens/HomeScreen.tsx
```tsx
import { useEffect, useState } from 'react';
import { View, Text, FlatList, TextInput, Button } from 'react-native';
import EquipmentItem from '../components/EquipmentItem';
import { listEquipments } from '../services/equipment';
import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import type { RootStackParamList } from '../navigation';

export default function HomeScreen({ navigation }: NativeStackScreenProps<RootStackParamList, 'Home'>) {
  const [items, setItems] = useState<any[]>([]);
  const [search, setSearch] = useState('');

  async function load() {
    const data = await listEquipments(search);
    setItems(data);
  }

  useEffect(() => { load(); }, []);

  return (
    <View style={{ flex: 1, padding: 16, gap: 8 }}>
      <TextInput
        placeholder="Buscar por nome ou tag"
        value={search}
        onChangeText={setSearch}
        onSubmitEditing={load}
        style={{ borderWidth: 1, borderColor: '#ccc', borderRadius: 8, padding: 10 }}
      />

      <View style={{ flexDirection: 'row', gap: 8, justifyContent: 'space-between' }}>
        <Button title="Cadastrar" onPress={() => navigation.navigate('EquipmentForm')} />
        <Button title="Empréstimo" onPress={() => navigation.navigate('Loan', { id: 0 })} />
        <Button title="Histórico" onPress={() => navigation.navigate('History')} />
        <Button title="Atualizar" onPress={load} />
      </View>

      <FlatList
        data={items}
        keyExtractor={(item) => String(item.id)}
        renderItem={({ item }) => (
          <EquipmentItem
            name={item.name}
            tag={item.tag}
            status={item.status}
            onPress={() => navigation.navigate('EquipmentForm', { id: item.id })}
          />
        )}
      />
    </View>
  );
}
```

---

## 12) src/screens/EquipmentFormScreen.tsx
```tsx
import { useEffect, useState } from 'react';
import { View, TextInput, Button, Alert } from 'react-native';
import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import type { RootStackParamList } from '../navigation';
import { getEquipment, upsertEquipment, deleteEquipment } from '../services/equipment';

export default function EquipmentFormScreen({ route, navigation }: NativeStackScreenProps<RootStackParamList, 'EquipmentForm'>) {
  const id = route.params?.id;
  const [name, setName] = useState('');
  const [tag, setTag] = useState('');

  useEffect(() => {
    (async () => {
      if (id) {
        const eq = await getEquipment(id);
        if (eq) { setName(eq.name); setTag(eq.tag ?? ''); }
      }
    })();
  }, [id]);

  async function save() {
    if (!name.trim()) return Alert.alert('Atenção', 'Informe o nome.');
    await upsertEquipment({ id, name, tag });
    navigation.goBack();
  }

  async function remove() {
    if (!id) return;
    await deleteEquipment(id);
    navigation.goBack();
  }

  return (
    <View style={{ flex: 1, padding: 16, gap: 12 }}>
      <TextInput placeholder="Nome do equipamento" value={name} onChangeText={setName} style={{ borderWidth: 1, borderColor: '#ccc', borderRadius: 8, padding: 10 }} />
      <TextInput placeholder="Tag/Patrimônio (opcional)" value={tag} onChangeText={setTag} style={{ borderWidth: 1, borderColor: '#ccc', borderRadius: 8, padding: 10 }} />
      <Button title="Salvar" onPress={save} />
      {!!id && <Button title="Excluir" color="tomato" onPress={remove} />}
    </View>
  );
}
```

---

## 13) src/screens/LoanScreen.tsx
```tsx
import { useEffect, useState } from 'react';
import { View, Text, TextInput, Button, Alert, FlatList, Pressable } from 'react-native';
import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import type { RootStackParamList } from '../navigation';
import { listEquipments, createLoan, returnLoan } from '../services/equipment';

export default function LoanScreen({ navigation }: NativeStackScreenProps<RootStackParamList, 'Loan'>) {
  const [items, setItems] = useState<any[]>([]);
  const [borrower, setBorrower] = useState('');

  async function load() {
    const data = await listEquipments('');
    setItems(data);
  }

  useEffect(() => { load(); }, []);

  async function handleLoan(equipment: any) {
    if (!borrower.trim()) return Alert.alert('Atenção', 'Informe o responsável/usuário.');
    await createLoan({ equipment_id: equipment.id, borrower });
    setBorrower('');
    await load();
    Alert.alert('Sucesso', 'Empréstimo registrado.');
  }

  async function handleReturn(equipment: any) {
    await returnLoan(equipment.id);
    await load();
    Alert.alert('Sucesso', 'Devolução registrada.');
  }

  return (
    <View style={{ flex: 1, padding: 16, gap: 12 }}>
      <TextInput placeholder="Responsável (quem leva)" value={borrower} onChangeText={setBorrower} style={{ borderWidth: 1, borderColor: '#ccc', borderRadius: 8, padding: 10 }} />
      <FlatList
        data={items}
        keyExtractor={i => String(i.id)}
        renderItem={({ item }) => (
          <View style={{ paddingVertical: 10, borderBottomWidth: 1, borderColor: '#eee' }}>
            <Text style={{ fontWeight: '600' }}>{item.name} {item.tag ? `- ${item.tag}` : ''}</Text>
            <Text style={{ color: item.status === 'emprestado' ? 'tomato' : 'green' }}>{item.status}</Text>
            {item.status === 'disponivel' ? (
              <Button title="Emprestar" onPress={() => handleLoan(item)} />
            ) : (
              <Button title="Devolver" onPress={() => handleReturn(item)} />
            )}
          </View>
        )}
      />
    </View>
  );
}
```

---

## 14) src/screens/HistoryScreen.tsx
```tsx
import { useEffect, useState } from 'react';
import { View, Text, FlatList } from 'react-native';
import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import type { RootStackParamList } from '../navigation';
import { listHistory } from '../services/equipment';

export default function HistoryScreen({}: NativeStackScreenProps<RootStackParamList, 'History'>) {
  const [items, setItems] = useState<any[]>([]);

  useEffect(() => {
    (async () => setItems(await listHistory()))();
  }, []);

  return (
    <View style={{ flex: 1, padding: 16 }}>
      <FlatList
        data={items}
        keyExtractor={(i) => String(i.id)}
        renderItem={({ item }) => (
          <View style={{ paddingVertical: 10, borderBottomWidth: 1, borderColor: '#eee' }}>
            <Text style={{ fontWeight: '600' }}>{item.name} {item.tag ? `- ${item.tag}` : ''}</Text>
            <Text>Por: {item.borrower}</Text>
            <Text>Saída: {new Date(item.loan_date).toLocaleString()}</Text>
            <Text>Retorno: {item.return_date ? new Date(item.return_date).toLocaleString() : '—'}</Text>
          </View>
        )}
      />
    </View>
  );
}
```

---

## 15) Critérios de aceitação (prontos p/ apresentação)
- Cadastrar/editar/excluir equipamentos.
- Buscar por nome/tag.
- Emprestar e devolver com 1 toque.
- Histórico completo com datas.
- Funciona offline; dados persistem em SQLite.
- UI simples e responsiva.

---

## 16) Divisão de trabalho (5 pessoas)
1. **Back-end local/DB**: schema, serviços (CRUD), testes de persistência.
2. **UI/UX**: componentes, padronização, acessibilidade, feedbacks.
3. **Fluxos de negócio**: regras de empréstimo/devolução e validações.
4. **Qualidade/Testes**: casos de teste manuais e E2E (Detox opcional), checklist.
5. **Documentação/Apresentação**: README, vídeo demo, slides, planos de evolução.

---

## 17) Evoluções futuras (opcionais)
- Sincronização com API (NestJS/Flask) quando houver internet.
- Login simples (PIN) e perfis (admin/usuário).
- Scanner de QR Code para buscar tag/patrimônio.
- Exportação CSV do histórico.

---

> Com esses arquivos, o app já abre, cria o banco, cadastra equipamentos, empresta/devolve e lista o histórico. Se quiser, posso gerar um **passo a passo com prints** e um **README para o repositório**.

