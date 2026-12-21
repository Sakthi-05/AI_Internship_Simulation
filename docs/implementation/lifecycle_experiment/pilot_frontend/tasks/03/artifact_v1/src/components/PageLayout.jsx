import React from 'react';
import Button from './Button.jsx';
import Card from './Card.jsx';
export default function PageLayout() {
 return <><header><h1>Room reservations</h1><nav aria-label="Primary navigation"><a href="#rooms">Rooms</a></nav></header>
 <main id="rooms"><section aria-labelledby="title"><h2 id="title">Rooms</h2><Card title="Sample room"><p>Local synthetic room.</p><Button>View room</Button></Card></section></main>
 <footer><p>Local demonstration only.</p></footer></>;
}
