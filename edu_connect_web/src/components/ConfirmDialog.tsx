import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { ConfirmContext, type ConfirmOptions } from './confirmContextValue';
import { useLocale } from '../lib/i18n';

interface PendingConfirm {
  options: ConfirmOptions;
  resolve: (result: boolean | string | null) => void;
}

export function ConfirmProvider({ children }: { children: ReactNode }) {
  const { t } = useLocale();
  const [pending, setPending] = useState<PendingConfirm | null>(null);
  const [promptValue, setPromptValue] = useState('');
  const confirmBtnRef = useRef<HTMLButtonElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);

  const closeWith = useCallback(
    (result: boolean | string | null) => {
      const current = pending;
      setPending(null);
      setPromptValue('');
      const prev = previousFocusRef.current;
      previousFocusRef.current = null;
      if (prev && typeof prev.focus === 'function') {
        window.setTimeout(() => prev.focus(), 0);
      }
      current?.resolve(result);
    },
    [pending],
  );

  const confirm = useCallback((options: ConfirmOptions | string): Promise<boolean> => {
    const normalized: ConfirmOptions = typeof options === 'string' ? { message: options } : options;
    previousFocusRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    return new Promise<boolean>((resolve) => {
      setPromptValue('');
      setPending({
        options: normalized,
        resolve: (value) => resolve(Boolean(value)),
      });
    });
  }, []);

  const prompt = useCallback((options: ConfirmOptions): Promise<string | null> => {
    previousFocusRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    return new Promise<string | null>((resolve) => {
      setPromptValue(options.defaultValue ?? '');
      setPending({
        options: { ...options, promptLabel: options.promptLabel ?? options.message },
        resolve: (value) => resolve(typeof value === 'string' ? value : null),
      });
    });
  }, []);

  useEffect(() => {
    if (!pending) return;
    if (pending.options.promptLabel) {
      inputRef.current?.focus();
    } else {
      confirmBtnRef.current?.focus();
    }
  }, [pending]);

  const isPrompt = Boolean(pending?.options.promptLabel);
  const minLen = pending?.options.minLength ?? 0;
  const trimmedPrompt = promptValue.trim();
  const canConfirmPrompt = !isPrompt || trimmedPrompt.length >= minLen;

  return (
    <ConfirmContext.Provider value={{ confirm, prompt }}>
      {children}
      {pending &&
        createPortal(
          <div
            className="workspace-modal-backdrop"
            onKeyDown={(event) => {
              if (event.key === 'Escape') {
                event.stopPropagation();
                closeWith(isPrompt ? null : false);
              }
            }}
          >
            <div
              className="workspace-modal"
              role="dialog"
              aria-modal="true"
              aria-labelledby="confirm-dialog-title"
              style={{ maxWidth: 440 }}
            >
              <h2 id="confirm-dialog-title" className="dashboard-section-title dashboard-section-title--plain">
                {pending.options.title ?? (isPrompt ? t('common.edit') : t('common.confirm'))}
              </h2>
              <p className="dashboard-section-copy">{pending.options.message}</p>
              {isPrompt && (
                <div className="form-group">
                  <label className="form-label" htmlFor="confirm-dialog-input">
                    {pending.options.promptLabel}
                  </label>
                  <input
                    ref={inputRef}
                    id="confirm-dialog-input"
                    className="form-input"
                    value={promptValue}
                    readOnly={pending.options.readOnly}
                    onChange={(event) => setPromptValue(event.target.value)}
                    onKeyDown={(event) => {
                      if (event.key === 'Enter' && canConfirmPrompt) {
                        event.preventDefault();
                        closeWith(trimmedPrompt);
                      }
                    }}
                  />
                </div>
              )}
              <div className="table-actions" style={{ justifyContent: 'flex-end', marginTop: '1rem' }}>
                <button
                  type="button"
                  className="btn btn-secondary btn-compact"
                  onClick={() => closeWith(isPrompt ? null : false)}
                >
                  {pending.options.cancelLabel ?? t('common.cancel')}
                </button>
                <button
                  ref={confirmBtnRef}
                  type="button"
                  className={`btn btn-compact ${pending.options.danger ? 'btn-danger' : 'btn-primary'}`}
                  disabled={!canConfirmPrompt}
                  onClick={() => closeWith(isPrompt ? trimmedPrompt : true)}
                >
                  {pending.options.confirmLabel ?? t('common.confirm')}
                </button>
              </div>
            </div>
          </div>,
          document.body,
        )}
    </ConfirmContext.Provider>
  );
}
