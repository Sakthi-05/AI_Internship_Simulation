import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";

function Catalogue() {
  const [items, setItems] = useState([]);
  const [status, setStatus] = useState("Loading equipment…");
  const [reservationStatus, setReservationStatus] = useState("");
  useEffect(() => {
    fetch("/api/equipment")
      .then(response => { if (!response.ok) throw new Error(); return response.json(); })
      .then(data => { setItems(data); setStatus(data.length ? "" : "No equipment listed."); })
      .catch(() => setStatus("Catalogue unavailable. Try again after checking the local API."));
  }, []);

  async function reserve(event) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    const equipmentId = values.get("equipmentId");
    try {
      const response = await fetch(`/api/equipment/${encodeURIComponent(equipmentId)}/reservations`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          key: values.get("key"), borrower: values.get("borrower"),
          starts: new Date(values.get("starts")).toISOString(), ends: new Date(values.get("ends")).toISOString(),
        }),
      });
      const result = await response.json();
      setReservationStatus(response.ok ? `Reservation ${result.key} saved.` : result.error);
    } catch {
      setReservationStatus("Could not submit the reservation. Check the dates and local API, then retry.");
    }
  }

  return <main><h1>Campus equipment lending</h1><p role="status">{status}</p>
    <ul>{items.map(item => <li key={item.equipmentId}>
      {item.label} · {item.maintenance ? "Maintenance hold" : "Check reservation dates"}
    </li>)}</ul>
    <form onSubmit={reserve}>
      <h2>Request a reservation</h2>
      <label>Equipment <select name="equipmentId" required>
        {items.filter(item => !item.maintenance).map(item =>
          <option key={item.equipmentId} value={item.equipmentId}>{item.label}</option>)}
      </select></label>
      <label>Borrower ID <input name="borrower" required /></label>
      <label>Reservation reference <input name="key" required /></label>
      <label>Start <input name="starts" type="datetime-local" required /></label>
      <label>Return by <input name="ends" type="datetime-local" required /></label>
      <button disabled={!items.some(item => !item.maintenance)}>Reserve</button>
      <p role="status">{reservationStatus}</p>
    </form>
  </main>;
}
createRoot(document.getElementById("root")).render(<Catalogue />);
