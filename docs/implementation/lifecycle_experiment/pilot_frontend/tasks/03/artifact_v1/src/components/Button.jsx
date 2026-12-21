import React from 'react';
/** @param {{children: React.ReactNode, disabled?: boolean, onClick?: () => void}} props Reusable action button. */
export default function Button({children, disabled=false, onClick}) {
  return <button type="button" disabled={disabled} onClick={onClick}>{children}</button>;
}
