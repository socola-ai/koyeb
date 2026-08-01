/**
 * API client with JWT refresh, timeout, and offline-aware errors.
 */

import { config } from './config.js';
import { session } from './store.js';

export class ApiError extends Error {
  constructor(status, message, code = '') {
    super(message);
    this.status = status;
    this.code = code;
  }
}

const API_TIMEOUT = 20000; // 20s default

const url = path => `${config.apiBase}${path}`;

async function parse(response) {
  return response.json().catch(() => null);
}

async function refresh() {
  const current = session.get();
  if (!current?.refreshToken) return false;
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), API_TIMEOUT);
  try {
    const response = await fetch(url('/api/auth/refresh'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refreshToken: current.refreshToken }),
      signal: controller.signal,
    });
    const body = await parse(response);
    if (!response.ok || !body?.success) return false;
    session.set({ ...current, accessToken: body.data.accessToken, refreshToken: body.data.refreshToken });
    return true;
  } catch {
    return false;
  } finally {
    clearTimeout(timeout);
  }
}

async function request(path, init = {}, retried = false) {
  const current = session.get();
  const headers = new Headers(init.headers);
  if (init.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json');
  if (current?.accessToken) headers.set('Authorization', `Bearer ${current.accessToken}`);

  // AbortController gives every request a hard timeout.
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), init.timeout || API_TIMEOUT);
  const signal = init.signal || controller.signal;

  let response;
  try {
    response = await fetch(url(path), { ...init, headers, credentials: 'include', signal });
  } catch (cause) {
    if (cause?.name === 'AbortError') throw new ApiError(0, 'The request took too long. Please try again.');
    throw new ApiError(0, 'You appear to be offline.');
  } finally {
    clearTimeout(timeout);
  }

  if (response.status === 401 && !retried && await refresh()) return request(path, init, true);
  const body = await parse(response);
  if (!response.ok || !body?.success) throw new ApiError(response.status, body?.error?.message || 'The request could not be completed.', body?.error?.code);
  return body;
}

const q = values => new URLSearchParams(Object.entries(values).filter(([, value]) => value !== undefined && value !== null && value !== '')).toString();

export const api = {
  raw: request,
  oauthUrl: () => request('/api/auth/google-url'),
  google: idToken => request('/api/auth/google', { method: 'POST', body: JSON.stringify({ idToken }) }),
  googleCode: code => request('/api/auth/google/code', { method: 'POST', body: JSON.stringify({ code }) }),
  me: () => request('/api/auth/me'),
  logout: () => request('/api/auth/logout', { method: 'POST', body: JSON.stringify({ refreshToken: session.get()?.refreshToken }) }),
  logoutAll: () => request('/api/auth/logout-all', { method: 'POST' }),
  updateMe: data => request('/api/users/me', { method: 'PUT', body: JSON.stringify(data) }),
  usernameCheck: name => request(`/api/users/username-check/${encodeURIComponent(name)}`),
  searchUsers: (query, cursor) => request(`/api/users/search?${q({ query, limit: 20, cursor })}`),
  friends: () => request('/api/friends/'),
  pending: () => request('/api/friends/requests/pending'),
  outgoing: () => request('/api/friends/requests/outgoing'),
  blocked: () => request('/api/friends/blocked'),
  friendRequest: receiverId => request('/api/friends/request', { method: 'POST', body: JSON.stringify({ receiverId }) }),
  acceptRequest: id => request(`/api/friends/request/${id}/accept`, { method: 'POST' }),
  rejectRequest: id => request(`/api/friends/request/${id}/reject`, { method: 'POST' }),
  cancelRequest: id => request(`/api/friends/request/${id}/cancel`, { method: 'POST' }),
  removeFriend: id => request(`/api/friends/${id}`, { method: 'DELETE' }),
  block: userId => request('/api/friends/block', { method: 'POST', body: JSON.stringify({ userId }) }),
  unblock: userId => request(`/api/friends/block/${userId}`, { method: 'DELETE' }),
  conversations: () => request('/api/conversations'),
  conversation: id => request(`/api/conversations/${id}`),
  createConversation: input => request('/api/conversations', { method: 'POST', body: JSON.stringify(input) }),
  read: (id, messageId) => request(`/api/conversations/${id}/read`, { method: 'POST', body: JSON.stringify({ messageId }) }),
  unread: () => request('/api/conversations/unread/count'),
  history: (id, cursor) => request(`/api/messages/history/${id}?${q({ limit: 50, cursor })}`),
  send: input => request('/api/messages', { method: 'POST', body: JSON.stringify(input) }),
  edit: (id, content) => request(`/api/messages/${id}`, { method: 'PUT', body: JSON.stringify({ content }) }),
  delete: id => request(`/api/messages/${id}`, { method: 'DELETE' }),
  deleteForMe: id => request(`/api/messages/${id}/for-me`, { method: 'DELETE' }),
  forward: (id, targetConversationId) => request(`/api/messages/${id}/forward`, { method: 'POST', body: JSON.stringify({ targetConversationId }) }),
  pin: id => request(`/api/messages/${id}/pin`, { method: 'POST' }),
  unpin: id => request(`/api/messages/${id}/unpin`, { method: 'POST' }),
  pinned: id => request(`/api/messages/pinned/${id}`),
  react: (id, emoji) => request(`/api/messages/${id}/react`, { method: 'POST', body: JSON.stringify({ emoji }) }),
  unreact: (id, emoji) => request(`/api/messages/${id}/react/${encodeURIComponent(emoji)}`, { method: 'DELETE' }),
  seen: (id, conversationId) => request(`/api/messages/${id}/seen`, { method: 'POST', body: JSON.stringify({ conversationId }) }),
  delivered: id => request(`/api/messages/${id}/delivered`, { method: 'POST' }),
  searchMessages: (query, conversationId) => request(`/api/messages/search?${q({ q: query, conversationId, limit: 20 })}`),
  notifications: cursor => request(`/api/notifications?${q({ limit: 20, cursor })}`),
  notificationCount: () => request('/api/notifications/unread/count'),
  readNotification: id => request(`/api/notifications/${id}/read`, { method: 'POST' }),
  readNotifications: () => request('/api/notifications/read/all'),
  detect: urlValue => request('/api/uploads/detect', { method: 'POST', body: JSON.stringify({ url: urlValue }) }),
};

export default api;