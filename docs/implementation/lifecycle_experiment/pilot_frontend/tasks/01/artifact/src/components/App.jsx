import React from 'react';
import mark from '../assets/mark.svg';

export default function App() {
  return <main className="shell"><img src={mark} alt="" width="48" height="48" />
    <h1>Room reservations</h1>
    <p>The local project shell is ready. Reservation features will be added in later tasks.</p>
    <section aria-labelledby="status"><h2 id="status">Project status</h2><p>Using synthetic local data only.</p></section>
  </main>;
}
