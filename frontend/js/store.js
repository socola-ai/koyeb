const SESSION_KEY = 'mingle.session.v1';
const UI_KEY = 'mingle.ui.v1';

const parse = (key, fallback) => { try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { localStorage.removeItem(key); return fallback; } };
export const session = {
  get: () => parse(SESSION_KEY, null),
  set: value => localStorage.setItem(SESSION_KEY, JSON.stringify(value)),
  clear: () => localStorage.removeItem(SESSION_KEY),
};
export const uiState = {
  get: () => parse(UI_KEY, { theme: 'system', activeConversationId: null }),
  set: value => localStorage.setItem(UI_KEY, JSON.stringify(value)),
  update: patch => uiState.set({ ...uiState.get(), ...patch }),
};
