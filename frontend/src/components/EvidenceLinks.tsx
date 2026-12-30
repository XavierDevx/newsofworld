import type { Dossier } from "../context";
import { useI18n } from "../i18n";
import { safeHttpUrl } from "../lib";

/** The news behind a statement: title when known, and always the outlet. */
export function EvidenceLinks({ dossier, ids }: { dossier: Dossier; ids: string[] }) {
  const { t } = useI18n();
  return (
    <ul className="context-news">
      {ids.map((id) => {
        const item = dossier.evidence.find((e) => e.id === id);
        const href = item && safeHttpUrl(item.url);
        if (!item || !href) return null;
        return (
          <li key={id}>
            <a href={href} target="_blank" rel="noopener noreferrer">
              {item.title ? <span className="context-headline">{item.title}</span> : null}
              <span className="context-outlet">{item.publisher}</span>
              <span className="visually-hidden"> {t("opensNewTab")}</span>
            </a>
          </li>
        );
      })}
    </ul>
  );
}
