import { createContext, useContext } from 'react';

export interface ConfirmOptions {
  title?: string;
  message: string;
  confirmLabel?: string;
  cancelLabel?: string;
  danger?: boolean;
  promptLabel?: string;
  defaultValue?: string;
  minLength?: number;
  readOnly?: boolean;
}

export interface ConfirmContextValue {
  confirm: (options: ConfirmOptions | string) => Promise<boolean>;
  prompt: (options: ConfirmOptions) => Promise<string | null>;
}

export const ConfirmContext = createContext<ConfirmContextValue>({
  confirm: async () => false,
  prompt: async () => null,
});

export function useConfirm(): ConfirmContextValue {
  return useContext(ConfirmContext);
}
