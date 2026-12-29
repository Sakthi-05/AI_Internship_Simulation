import { timingSafeEqual } from "node:crypto";
import { Router } from "express";
import { Inventory } from "./inventory.mjs";

export const loanRoutes = Router();
function deskAuthorized(req) {
  const supplied = Buffer.from(req.get("x-desk-key") ?? "");
  const expected = Buffer.from(process.env.DEMO_DESK_KEY ?? "");
  return expected.length > 0 && supplied.length === expected.length && timingSafeEqual(supplied, expected);
}
loanRoutes.get("/desk/overdue", async (req, res, next) => {
  if (!deskAuthorized(req)) return res.sendStatus(403);
  try {
    const now = new Date();
    const rows = await Inventory.find({ bookings: { $elemMatch: { state: "checked_out", ends: { $lt: now } } } }).lean();
    return res.json(rows.flatMap(item => item.bookings
      .filter(row => row.state === "checked_out" && row.ends < now)
      .map(row => ({ equipmentId: item.equipmentId, key: row.key, ends: row.ends }))));
  } catch (error) { next(error); }
});
loanRoutes.patch("/:equipmentId/loans/:key", async (req, res, next) => {
  if (!deskAuthorized(req)) return res.sendStatus(403);
  const { borrower, state, condition } = req.body;
  const prior = { checked_out: "reserved", returned: "checked_out" }[state];
  if (typeof borrower !== "string" || !borrower.trim() || !prior ||
      (state === "returned" && (typeof condition !== "string" || !condition.trim()))) return res.sendStatus(422);
  try {
    const booking = { key: req.params.key, borrower, state: prior };
    const changes = { "bookings.$.state": state };
    if (state === "returned") changes["bookings.$.condition"] = condition;
    const result = await Inventory.updateOne({
      equipmentId: req.params.equipmentId, ...(state === "checked_out" ? { maintenance: false } : {}),
      bookings: { $elemMatch: booking },
    }, { $set: changes });
    return result.modifiedCount ? res.json({ state }) : res.sendStatus(409);
  } catch (error) { next(error); }
});
