import React from 'react';

export default function PageLayout() {
  return <>
    <a className="skip" href="#main-content">Skip to main content</a>
    <header><h1>Room reservations</h1>
      <nav aria-label="Primary navigation"><ul><li><a href="#rooms">Rooms</a></li><li><a href="#help">Help</a></li></ul></nav>
    </header>
    <main id="main-content" tabIndex={-1}>
      <section id="rooms" aria-labelledby="rooms-title"><h2 id="rooms-title">Rooms</h2>
        <article><h3>Local sample room</h3><p>Availability is synthetic for this layout task.</p><button type="button" aria-label="View sample room">View room</button></article>
      </section>
      <section id="help" aria-labelledby="help-title"><h2 id="help-title">Help</h2><p>Use the navigation links to move between sections.</p></section>
    </main>
    <footer><p>Local project shell; no external services.</p></footer>
  </>;
}
