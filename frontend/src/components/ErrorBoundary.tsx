import { Component, type ReactNode } from "react";
import { useI18n } from "../i18n";

function Failed() {
  const { t } = useI18n();
  return (
    <div role="alert">
      <h1 className="page-title">{t("loadError")}</h1>
      <p style={{ marginTop: "1rem" }}>
        <button type="button" onClick={() => window.location.reload()}>
          {t("retry")}
        </button>
      </p>
    </div>
  );
}

/** A render error shows the normal error state instead of a blank page. Reset it by changing `key`. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? <Failed /> : this.props.children;
  }
}
