/**
 * Build-time switches. `VITE_READER=off` (netlify.toml) is for a host with no `/read`, such as the
 * snapshot Worker (Task 35): no "Read here" link and no request. Anything else, unset included, keeps
 * the reader.
 */
export const READER: boolean = import.meta.env.VITE_READER !== "off";
