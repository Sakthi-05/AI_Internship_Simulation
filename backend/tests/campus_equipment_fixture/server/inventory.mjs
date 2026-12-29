import mongoose from "mongoose";

export function validLabel(label) {
  return typeof label === "string" && label.trim().length > 0;
}
const reservation = new mongoose.Schema({
  key: String, borrower: String, starts: Date, ends: Date,
  state: { type: String, enum: ["reserved", "checked_out", "returned"] },
  condition: String,
}, { _id: false });
export const Inventory = mongoose.model("Equipment", new mongoose.Schema({
  equipmentId: { type: String, required: true, unique: true },
  label: { type: String, required: true, validate: validLabel },
  maintenance: { type: Boolean, default: false },
  bookings: [reservation],
}));
