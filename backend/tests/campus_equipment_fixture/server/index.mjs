import express from "express";
import mongoose from "mongoose";
import { Inventory } from "./inventory.mjs";
import { reservationRoutes } from "./reservations.mjs";
import { loanRoutes } from "./loans.mjs";

const app = express();
app.use(express.json());
app.get("/api/equipment", async (_req, res, next) => {
  try { res.json(await Inventory.find().sort({ equipmentId: 1 }).lean()); }
  catch (error) { next(error); }
});
app.use("/api/equipment", reservationRoutes);
app.use("/api/equipment", loanRoutes);
app.use((error, _req, res, _next) => {
  res.status(error.status ?? 500).json({ error: error.status ? error.message : "Equipment service unavailable" });
});
if (!process.env.MONGO_URL) throw new Error("Set MONGO_URL before startup");
await mongoose.connect(process.env.MONGO_URL);
app.listen(3001, "127.0.0.1");
