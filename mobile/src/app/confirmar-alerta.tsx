import { AlertTokenPage } from '@/components/site/AlertTokenPage';

export default function ConfirmarAlerta() {
  return (
    <AlertTokenPage
      action="confirm"
      title="Confirmar aviso de máquina"
      done="Aviso confirmado. Mandamos um e-mail quando uma máquina parecida for anunciada perto de você."
    />
  );
}
