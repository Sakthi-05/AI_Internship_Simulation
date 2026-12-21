# Room reservations — local frontend shell

This React application provides a local, synthetic-data-only project shell; it does not implement reservation workflows yet. It uses HTML, CSS, JavaScript, React and Vite. No cloud account is required.

## Requirements and setup

Use Node.js 24 and npm 11. From the project root, run `npm install` to install the exact direct dependency versions declared in package.json. Then run `npm run dev`, open the loopback URL shown by Vite, and check that the page displays the Room reservations heading and the project-status section. Stop the server with Ctrl+C.

Run `npm run build` to produce the local production bundle and `npm run preview` to inspect that bundle locally. The `node_modules` and `dist` directories are generated locally and are not included in this submission.

## Source layout

- `index.html`: HTML entry point and root element.
- `src/main.jsx`: React entry point.
- `src/components/App.jsx`: placeholder application layout.
- `src/styles/app.css`: presentation and small-screen layout.
- `src/assets/mark.svg`: local static image.

## Limitations and troubleshooting

A successful build is not evidence of a browser rendering test unless one has actually been performed. If installation fails, confirm Node and npm versions and registry connectivity; do not commit credentials or environment files. If the development port is occupied, use the alternate loopback URL printed by Vite.
