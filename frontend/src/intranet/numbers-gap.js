/* WHY THERE ARE NO FIGURES OF YOUR OWN, in words somebody can act on. Four different empties, and
   only the last is about the person reading: a workspace with no Sisu connection, a connection that
   has not synced yet, an account with no roster entry, and a member who matched no agent. They were
   one sentence -- "an admin can set your Sisu address on the roster" -- which sent an owner whose
   workspace had no Sisu at all off to fix an email address. `short` finishes a sentence in the
   Sunburst band, where there is room for one. */
export function numbersGap(numbers, me, canConfigure) {
  if (!numbers.connected) {
    return {
      kind: "not_connected",
      title: "Sisu Is Not Connected",
      body: canConfigure
        ? "This workspace has no Sisu connection yet. Connect Sisu in the Axcion dashboard under Settings, Integrations, and production appears here after its first sync."
        : "This workspace has not connected Sisu yet. Your numbers appear here once an admin connects it.",
      short: "this workspace has not connected Sisu yet.",
    };
  }
  if (!numbers.synced_at) {
    return {
      kind: "not_synced",
      title: "Waiting For The First Sync",
      body: "Sisu is connected, but no sync has finished yet. Production appears here after the first one does.",
      short: "Sisu's first sync has not finished yet.",
    };
  }
  if (!numbers.on_roster) {
    return {
      kind: "not_on_roster",
      title: "You Are Not On The Roster",
      body: "Your own numbers come from the Sisu agent matched to your roster entry, and this account does not have one. Add yourself under People & roster in the console.",
      short: "this account is not on the workspace roster yet.",
    };
  }
  return {
    kind: "unmatched",
    title: "No Matching Sisu Agent",
    body: `We could not match ${me?.email || "your account"} to an agent in Sisu. An admin can set your Sisu address on the roster.`,
    short: "we have not matched your account to a Sisu agent yet.",
  };
}
