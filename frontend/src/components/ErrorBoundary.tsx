import { Component, type ErrorInfo, type ReactNode } from "react";
import { AlertTriangle } from "lucide-react";

interface Props { children: ReactNode; resetKey?: string }
interface State { error: Error | null }

/**
 * Attrape les erreurs d'affichage pour ne jamais montrer une page blanche.
 * Si resetKey change (ex. changement de page), l'erreur est effacée.
 */
export default class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("ErrorBoundary:", error, info.componentStack);
  }

  componentDidUpdate(prev: Props) {
    if (this.state.error && prev.resetKey !== this.props.resetKey) this.setState({ error: null });
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="empty-state error-boundary" role="alert">
        <AlertTriangle size={26} color="#ff8492" />
        <b>Une erreur est survenue</b>
        <span>Cet écran n'a pas pu s'afficher. Le reste de l'application fonctionne toujours.</span>
        <span className="mono">{this.state.error.message}</span>
        <div className="error-actions">
          <button className="btn secondary" onClick={() => this.setState({ error: null })}>Réessayer</button>
          <button className="btn primary" onClick={() => window.location.reload()}>Recharger la page</button>
        </div>
      </div>
    );
  }
}
