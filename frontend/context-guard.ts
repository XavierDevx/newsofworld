import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";

/** Exported dossiers that must never be published: a link nobody opened, or no licence. A static
 *  host builds whatever was committed, so the build is where this stops. */
export function unpublishable(dir: string): string[] {
  if (!existsSync(dir)) return [];
  return readdirSync(dir)
    .filter((name) => name.endsWith(".json") && name !== "index.json")
    .filter((name) => {
      const data = JSON.parse(readFileSync(join(dir, name), "utf8")) as { draft?: unknown; licence?: unknown };
      return data.draft !== false || !data.licence;
    })
    .sort();
}
