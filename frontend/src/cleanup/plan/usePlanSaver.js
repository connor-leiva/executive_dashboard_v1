/* Books Cleanup · Plan -- saving, what moved, Undo (build guide §5.3). Saving itself is the app's: saveChanges() and
   onSaved(). This hook adds the answer: before a save it keeps each plan's server totals, after the next payload
   lands it says what moved (moved.js), and it keeps what each path held before (`was`, from the server) so one Undo
   can put it back. */
import { useEffect, useRef, useState } from "react";
import { money, reasonOf } from "../kit.jsx";
import { saveChanges } from "../useCleanup.js";
import { num } from "./format.js";
import { moved, snap } from "./moved.js";

const F = { money, num };

export function usePlanSaver({ p, pick, onSaved }) {
  // what the page shows: null, or { where, busy } | { where, error } | { where, saved, text, canUndo }
  const [note, setNote] = useState(null);
  const last = useRef(null);                               // the change an Undo would put back
  const waiting = useRef(null);                            // a save whose sentence waits for the next payload
  const now = useRef({ p, pick });
  now.current = { p, pick };

  // The next payload after a save: build the sentence from the totals kept before and the ones just read.
  useEffect(() => {
    const w = waiting.current;
    if (!w) return;
    waiting.current = null;
    const said = typeof w.note === "function" ? w.note(p) : w.note;
    const text = moved(w.before, snap(p), w.planKey || now.current.pick, p.owner, F, said);
    setNote((n) => (n && n.saved && n.id === w.id ? { ...n, text } : n));
  }, [p]);

  const run = async (changes, { where = "top", planKey, note: said, undoing } = {}) => {
    const id = Date.now() + Math.random();
    const before = snap(now.current.p);
    setNote({ id, where, busy: true });
    try {
      const res = await saveChanges(changes);
      const was = Array.isArray(res?.was) && res.was.length === changes.length ? res.was : null;
      last.current = undoing || !was ? null : { changes, was, where, planKey };
      // Saved, and said so at once. The sentence fills in when the re-read lands; if the re-read fails the note still
      // says "Saved." and still offers Undo.
      waiting.current = { id, before, planKey, note: undoing ? "Put back the way it was." : said };
      setNote({ id, where, saved: true, text: "", canUndo: !!last.current });
      onSaved(res);
      return true;
    } catch (e) {
      // refused: the server's sentence, where the change was made. Nothing was saved, so nothing new to undo.
      setNote({ id, where, error: reasonOf(e) });
      return false;
    }
  };

  const save = (changes, opts) => run(changes, opts);
  const undo = () => {
    const l = last.current;
    if (!l) return undefined;
    return run(l.changes.map((c, i) => ({ path: c.path, value: l.was[i] })), { where: l.where, planKey: l.planKey, undoing: true });
  };
  return { note, save, undo };
}
