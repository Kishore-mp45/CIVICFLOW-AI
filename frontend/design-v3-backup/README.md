Design v3 ("living smart city") files, kept so the Civic Gazette redesign (v4) can be undone.
To restore: copy each *.bak back to its original place without .bak
(index.css, button.jsx in src/components/ui/, the layout files in src/components/layout/,
favicon.svg in public/, index.html here), and point src/routes/RootRedirect.jsx back at
features/landing/LandingPage. The v3 landing page itself is still in src/features/landing/.
