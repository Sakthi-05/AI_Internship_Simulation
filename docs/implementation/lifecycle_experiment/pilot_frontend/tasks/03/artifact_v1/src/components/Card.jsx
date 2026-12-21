import React from 'react';
/** @param {{title: string, children: React.ReactNode}} props Render a titled content card. */
export default function Card({title,children}) { return <article><h3>{title}</h3>{children}</article>; }
