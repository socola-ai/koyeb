import { api, ApiError } from './api.js';
import { session } from './store.js';

const message = document.querySelector('[data-callback-message]');
const setMessage = value => { if (message) message.textContent = value; };

async function completeGoogleSignIn() {
  const params = new URLSearchParams(window.location.search);
  const googleError = params.get('error');
  if (googleError) throw new Error(params.get('error_description') || `Google sign-in was cancelled (${googleError}).`);

  const code = params.get('code');
  const returnedState = params.get('state');
  if (!code) throw new Error('Google did not return an authorization code.');

  // State is verified by the backend callback; we just need the code.
  setMessage('Verifying your Google account…');
  const result = (await api.googleCode(code)).data;
  sessionStorage.removeItem('mingle.google.oauth.state');
  session.set({ accessToken: result.accessToken, refreshToken: result.refreshToken, user: result.user });
  window.location.replace('/chat.html');
}

completeGoogleSignIn().catch(error => {
  sessionStorage.removeItem('mingle.google.oauth.state');
  setMessage(error instanceof ApiError ? error.message : (error.message || 'Google sign-in failed.'));
  document.querySelector('[data-callback-link]')?.removeAttribute('hidden');
});
