import { Router } from "express";
import { Inventory } from "./inventory.mjs";
import { overlaps } from "./windows.mjs";

export const reservationRoutes = Router();
reservationRoutes.post("/:equipmentId/reservations", async (req, res, next) => {
  try {
    const { key, borrower } = req.body;
    const starts = new Date(req.body.starts);
    const ends = new Date(req.body.ends);
    if (typeof key !== "string" || !key.trim() || typeof borrower !== "string" || !borrower.trim() || !(starts < ends)) {
      return res.status(422).json({ error: "Reservation key, borrower and increasing dates are required" });
    }
    const equipmentId = req.params.equipmentId;
    const saved = await Inventory.findOneAndUpdate({
      equipmentId, maintenance: false,
      $and: [
        { bookings: { $not: { $elemMatch: { key } } } },
        { bookings: { $not: { $elemMatch: { state: { $ne: "returned" }, starts: { $lt: ends }, ends: { $gt: starts } } } } },
      ],
    }, { $push: { bookings: { key, borrower, starts, ends, state: "reserved" } } }, { new: true });
    if (saved) return res.status(201).json({ key, equipmentId });
    const current = await Inventory.findOne({ equipmentId }).lean();
    if (!current) return res.status(404).json({ error: "Equipment not found" });
    const duplicate = current.bookings.find(row => row.key === key);
    if (duplicate && duplicate.borrower === borrower && +duplicate.starts === +starts && +duplicate.ends === +ends) {
      return res.json({ key, equipmentId });
    }
    const conflict = current.bookings.some(row =>
      row.state !== "returned" && overlaps(starts, ends, row.starts, row.ends));
    return res.status(409).json({ error: conflict ? "Equipment already reserved" : "Equipment is unavailable or the key is in use" });
  } catch (error) { next(error); }
});
