/** Why a load failed, as far as the visitor can act on it: their connection, our service, or anything else. */
export function failureOf(error: Error, online: boolean): "offline" | "down" | "other" {
  if (!online) return "offline";
  // fetch rejects with a TypeError when there is no answer, and with a TimeoutError when it is too late
  return error instanceof TypeError || error.name === "TimeoutError" || error.name === "ServiceError" ? "down" : "other";
}
