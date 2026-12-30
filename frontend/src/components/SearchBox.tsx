import { useEffect, useState } from "react";
import { useLocation, useNavigationType, useSearchParams } from "react-router-dom";
import { useI18n } from "../i18n";
import { everything } from "../news";

/** What is typed lives in the address (`?q=`), so results can be reloaded and shared. */
export function SearchBox() {
  const { t } = useI18n();
  const [params, setParams] = useSearchParams();
  const asked = params.get("q") ?? "";
  const [text, setText] = useState(asked);
  // A link or "back" clears or restores the box. Its own navigations do not: they reach the address
  // late on a slow device, and would overwrite what was typed since.
  const { key, state } = useLocation();
  const own = useNavigationType() === "REPLACE" && (state as { typed?: boolean } | null)?.typed === true;
  useEffect(() => {
    if (!own) setText(asked);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return (
    <input
      type="search"
      className="search-box"
      aria-label={t("searchLabel")}
      placeholder={t("searchLabel")}
      value={text}
      onFocus={() => void everything()}
      onChange={(e) => {
        const next = e.target.value;
        setText(next);
        const changed = new URLSearchParams(params);
        if (next) changed.set("q", next);
        else changed.delete("q");
        setParams(changed, { replace: true, state: { typed: true } });
      }}
    />
  );
}
