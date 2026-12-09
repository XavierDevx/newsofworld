import { Component, type ReactNode } from "react";
import { useI18n } from "../i18n";

function Failed() {
  const { t } = useI18n();
  return (
    <div role="alert">
      <h1 className="page-title">{t("loadError")}</h1>
      <p className="gap-above">
        <button type="button" onClick={() => window.location.reload()}>
          {t("retry")}
        </button>
      </p>
    </div>
  );
}

/** A render error shows the normal error state instead of a blank page. Reset it by changing `key`. */
/** `resetKey` clears a failure without remounting the children: the section row keeps keyboard focus
 *  when only the query string changes (a remount would drop it to <body>). */
export class ErrorBoundary extends Component<
  { children: ReactNode; resetKey?: string },
  { failed: boolean }
> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  componentDidUpdate(prev: { resetKey?: string }) {
    if (this.state.failed && prev.resetKey !== this.props.resetKey) this.setState({ failed: false });
  }
  render() {
    return this.state.failed ? <Failed /> : this.props.children;
  }
}
