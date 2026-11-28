// What the page does with one answer from /api/reply, whatever way it was asked (voice, a sample clip
// or typing). Page effects arrive in `io`, so the order of the steps can be tested without a page.
import { mergeDanger, replyAction } from "./view-model.js";

const signsOf = (reply) => (reply.record && reply.record.danger_signs) || [];

// True when `next` holds a sign `prev` lacked, or a "check" sign that is now red.
const dangerGrew = (prev, next) =>
  next.some(
    (flag) =>
      !prev.some(
        (known) => known.code === flag.code && known.level === flag.level,
      ),
  );

// Every kind of reply can carry a newly heard danger sign, even one that asks to say it again. A
// patch is always taken over; any other reply only when it brought a new sign. Nothing is removed.
export function draftAfterReply(draft, reply, { isPatch }) {
  const danger = mergeDanger(draft.danger, signsOf(reply));
  const grew = dangerGrew(draft.danger, danger);
  if (!isPatch && !grew) return { draft, grew };
  return {
    grew,
    draft: {
      ...draft,
      record: reply.record,
      red: reply.red,
      missing: reply.missing,
      danger,
    },
  };
}

// io: getDraft, seq, adopt(draft, {counted}), flash(fields), speak(item) -> still current, toast(key),
// stopSpeech(), save(via), backToAwaiting().
export async function applyReply(reply, via, io) {
  const draft = io.getDraft();
  if (!draft) return;
  const { action, toastKey } = replyAction(reply.command);
  const isPatch = action === "patch";
  const seq = io.seq();
  const next = draftAfterReply(draft, reply, { isPatch });
  if (isPatch || next.grew) {
    io.adopt(next.draft, { counted: isPatch });
    if (isPatch) io.flash(reply.changed);
  }
  // The spoken text comes before the toast: if the voice fails, its notice must not hide the toast.
  if (reply.speak && (!(await io.speak(reply.speak)) || seq !== io.seq()))
    return;
  if (action === "confirm") {
    await io.save(via);
    return;
  }
  if (toastKey) io.toast(toastKey);
  if (action === "stop") io.stopSpeech();
  io.backToAwaiting();
}
