import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useI18n } from "../i18n";
import { everything } from "../news";

/** What is typed lives in the address (`?q=`), so results can be reloaded and shared. */
export function SearchBox() {
  const { t } = useI18n();
  const [params, setParams] = useSearchParams();
  const asked = params.get("q") ?? "";
  const [text, setText] = useState(asked);
  useEffect(() => setText(asked), [asked]); // a filter link or "back" clears or restores it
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
        setParams(changed, { replace: true });
      }}
    />
  );
}
