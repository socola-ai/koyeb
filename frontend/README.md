# Mingle — Vanilla frontend

This is a dependency-free HTML/CSS/ES2023-module client for the existing backend in `../src`.

Serve this folder from an HTTP origin allowed by `CORS_ORIGIN` (the backend default is `http://localhost:3001`):

```powershell
cd frontend
python -m http.server 3001
```

Open `http://localhost:3001`. The default API target is `http://localhost:3000`; edit `js/config.js` only when deploying to a different backend URL. Google sign-in obtains the public OAuth client ID from the existing `/api/auth/google-url` endpoint. No credentials are stored in this project.

Pages: `login.html`, `chat.html`, `friends.html`, `profile.html`, `settings.html`, and `404.html`.

The client uses the backend's real JWT refresh flow, cursor-based history, Socket.IO events, friend/request APIs, message actions, notification APIs, and attachment/image metadata. It never creates mock conversations or fake users. Session and selected-conversation state are persisted only in browser local storage.
