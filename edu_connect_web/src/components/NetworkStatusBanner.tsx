import { useEffect, useState } from 'react';
import { Clock, ShieldAlert, WifiOff, X } from 'lucide-react';
import {
  consumePermissionDenied,
  NETWORK_STATUS_EVENT,
  PERMISSION_DENIED_EVENT,
} from '../lib/api';
import { useLocale } from '../lib/i18n';

interface NetworkConnectionLike extends EventTarget {
  effectiveType?: string;
  saveData?: boolean;
}

function getBrowserConnection(): NetworkConnectionLike | null {
  if (typeof navigator === 'undefined') return null;
  const nav = navigator as Navigator & {
    connection?: NetworkConnectionLike;
    mozConnection?: NetworkConnectionLike;
    webkitConnection?: NetworkConnectionLike;
  };
  return nav.connection ?? nav.mozConnection ?? nav.webkitConnection ?? null;
}

function isConnectionSlow(): boolean {
  const conn = getBrowserConnection();
  if (!conn) return false;
  return conn.effectiveType === 'slow-2g' || conn.effectiveType === '2g';
}

export default function NetworkStatusBanner() {
  const { t } = useLocale();
  const [isOffline, setIsOffline] = useState<boolean>(
    () => typeof navigator !== 'undefined' && navigator.onLine === false,
  );
  const [isSlowRequest, setIsSlowRequest] = useState<boolean>(false);
  const [isSlowConnection, setIsSlowConnection] = useState<boolean>(isConnectionSlow);
  const [permissionDeniedMsg, setPermissionDeniedMsg] = useState<string | null>(() =>
    consumePermissionDenied(),
  );

  useEffect(() => {
    if (permissionDeniedMsg === null) return;
    const timer = window.setTimeout(() => setPermissionDeniedMsg(null), 6000);
    return () => window.clearTimeout(timer);
  }, [permissionDeniedMsg]);

  useEffect(() => {
    const handleOnline = () => setIsOffline(false);
    const handleOffline = () => setIsOffline(true);
    const handleNetworkStatus = (event: Event) => {
      const detail = (event as CustomEvent<{ offline?: boolean; slow?: boolean }>).detail;
      if (typeof detail?.offline === 'boolean') {
        setIsOffline(detail.offline);
      }
      if (typeof detail?.slow === 'boolean') {
        setIsSlowRequest(detail.slow);
      }
    };
    const handlePermissionDenied = (event: Event) => {
      const detail = (event as CustomEvent<{ message?: string }>).detail;
      consumePermissionDenied();
      setPermissionDeniedMsg(detail?.message ?? '');
    };
    const conn = getBrowserConnection();
    const handleConnectionChange = () => {
      setIsSlowConnection(isConnectionSlow());
    };

    window.addEventListener('online', handleOnline);
    window.addEventListener('offline', handleOffline);
    window.addEventListener(NETWORK_STATUS_EVENT, handleNetworkStatus);
    window.addEventListener(PERMISSION_DENIED_EVENT, handlePermissionDenied);
    conn?.addEventListener('change', handleConnectionChange);

    return () => {
      window.removeEventListener('online', handleOnline);
      window.removeEventListener('offline', handleOffline);
      window.removeEventListener(NETWORK_STATUS_EVENT, handleNetworkStatus);
      window.removeEventListener(PERMISSION_DENIED_EVENT, handlePermissionDenied);
      conn?.removeEventListener('change', handleConnectionChange);
    };
  }, []);

  const showSlow = !isOffline && (isSlowRequest || isSlowConnection);

  if (!isOffline && !showSlow && permissionDeniedMsg === null) {
    return null;
  }

  return (
    <div className="system-status-stack">
      {isOffline && (
        <div className="demo-banner demo-banner--danger" role="alert" aria-live="assertive">
          <WifiOff size={16} aria-hidden="true" />
          <span className="demo-banner-text">{t('network.offline')}</span>
        </div>
      )}

      {showSlow && (
        <div className="demo-banner demo-banner--alert" role="status" aria-live="polite">
          <Clock size={16} aria-hidden="true" />
          <span className="demo-banner-text">{t('network.slow')}</span>
        </div>
      )}

      {permissionDeniedMsg !== null && (
        <div className="demo-banner demo-banner--alert" role="alert" aria-live="polite">
          <ShieldAlert size={16} aria-hidden="true" />
          <span className="demo-banner-text">
            {permissionDeniedMsg || t('common.permissionDenied')}
          </span>
          <button
            type="button"
            className="btn btn-secondary btn-compact"
            onClick={() => setPermissionDeniedMsg(null)}
            aria-label={t('common.close')}
          >
            <X size={14} />
          </button>
        </div>
      )}
    </div>
  );
}
