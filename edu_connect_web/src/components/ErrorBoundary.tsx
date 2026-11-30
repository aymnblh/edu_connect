import { Component, type ErrorInfo, type ReactNode } from 'react';
import { t } from '../lib/i18n';

interface ErrorBoundaryProps {
  children: ReactNode;
}

interface ErrorBoundaryState {
  hasError: boolean;
  isChunkError: boolean;
}

export default class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = {
    hasError: false,
    isChunkError: false,
  };

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    const message = error?.message || '';
    const isChunkError =
      /Loading chunk|Failed to fetch dynamically imported module|Importing a module script failed/i.test(message);
    return { hasError: true, isChunkError };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error('Uncaught UI error:', error, info.componentStack);
  }

  handleReload = (): void => {
    window.location.reload();
  };

  render(): ReactNode {
    if (this.state.hasError) {
      return (
        <main className="error-state screen-min-height" role="alert">
          <div className="glass-card dashboard-card-pad" style={{ maxWidth: 460, textAlign: 'center' }}>
            <h2>{t('common.errorGeneric')}</h2>
            <p className="dashboard-section-copy">
              {this.state.isChunkError ? t('common.loading') : t('common.errorGeneric')}
            </p>
            <button type="button" className="btn btn-primary" onClick={this.handleReload}>
              {t('common.retry')}
            </button>
          </div>
        </main>
      );
    }

    return this.props.children;
  }
}
