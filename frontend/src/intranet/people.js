/* A REAL PERSON, OR NOTHING INVENTED. An account whose name was never filled in is shown by its
   email's local part, which is theirs, never by a made-up name. */
export function displayName(me) {
  const name = (me?.name || "").trim();
  if (name && name !== "Preview") return name;
  const email = (me?.email || "").trim();
  return email ? email.split("@")[0] : "";
}

/* One initial for a one-word name; an empty avatar rather than somebody else's monogram. */
export function initials(name) {
  const parts = (name || "").trim().split(/\s+/).filter(Boolean);
  return (parts.slice(0, 2).map((p) => p[0]).join("") || "").toUpperCase();
}
