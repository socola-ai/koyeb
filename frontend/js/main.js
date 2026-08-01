import { api, ApiError } from './api.js';
import { connect, socket } from './socket.js';
import { session, uiState } from './store.js';
import { initFileUpload } from './file-upload.js';
import { applyTheme, avatar, debounce, escapeHtml, formatTime, relativeTime, richText, setTheme, toast } from './ui.js';
import { config } from './config.js';

const page = document.body.dataset.page || 'chat';
const state = { me: null, conversations: [], friends: [], messages: [], active: null, historyCursor: null, hasMore: false, replyingTo: null, typing: new Set(), notifications: [] };
const byId = id => document.getElementById(id);
const memberFor = conversation => conversation?.members?.find(member => member.userId !== state.me?.id)?.user || state.me;
const unreadFor = conversation => conversation?.members?.find(member => member.userId === state.me?.id)?.unreadCount || 0;

/* ---------- Global error handler + offline banner ---------- */
let offlineBanner = null;
function showOfflineBanner() {
  if (offlineBanner) return;
  offlineBanner = document.createElement('div');
  offlineBanner.className = 'offline-banner';
  offlineBanner.innerHTML = '<span>You are offline.</span><button type="button">Retry</button>';
  offlineBanner.querySelector('button').addEventListener('click', () => {
    fetch(location.origin, { method: 'HEAD', cache: 'no-store' })
      .then(() => { hideOfflineBanner(); location.reload(); })
      .catch(() => toast('Still offline.', 'error'));
  });
  document.body.append(offlineBanner);
}
function hideOfflineBanner() { offlineBanner?.remove(); offlineBanner = null; }
window.addEventListener('offline', showOfflineBanner);
window.addEventListener('online', () => { hideOfflineBanner(); toast('Back online.'); });
window.addEventListener('error', (event) => {
  console.error('Uncaught error:', event.error || event.message);
  if (page !== 'error') toast('Something went wrong. Please retry.', 'error');
});
window.addEventListener('unhandledrejection', (event) => {
  console.error('Unhandled rejection:', event.reason);
  if (event.reason instanceof ApiError) toast(event.reason.message, 'error');
});

/* ---------- Loading skeletons ---------- */
function skeletonRows(count = 5) {
  return Array.from({ length: count }, () => '<div class="skeleton skeleton-row"></div>').join('');
}
function renderChatSkeleton() {
  const list = byId('conversation-list');
  const main = byId('chat-panel');
  if (list) list.innerHTML = skeletonRows(6);
  if (main) main.innerHTML = `<section class="welcome"><div class="skeleton skeleton-title"></div><div class="skeleton skeleton-text"></div><div class="skeleton skeleton-text" style="width:70%"></div></section>`;
}
function renderFriendsSkeleton() {
  const container = byId('friends-content');
  if (container) container.innerHTML = skeletonRows(6);
}

/* ---------- Error state with retry ---------- */
function renderErrorState(container, message, onRetry) {
  if (!container) return;
  container.innerHTML = `<div class="empty-list"><p>${escapeHtml(message)}</p><button class="button button-secondary retry-inline" type="button">Retry</button></div>`;
  container.querySelector('.retry-inline')?.addEventListener('click', onRetry);
}

async function restore() {
  applyTheme();
  if (!session.get()) return page === 'login' ? loginPage() : location.replace('login.html');
  try {
    state.me = (await api.me()).data;
    session.set({ ...session.get(), user: state.me });
  } catch (error) {
    session.clear();
    return location.replace('login.html');
  }
  if (page === 'login') return location.replace('chat.html');
  if (page === 'chat') renderChatSkeleton();
  if (page === 'friends') renderFriendsSkeleton();
  await Promise.all([loadNotifications(), page === 'friends' ? loadFriends() : page === 'chat' ? loadChat() : Promise.resolve()]);
  bindShell();
  connect({
    authenticated: () => toast('Realtime connection restored.'),
    receive_message: received,
    typing: startedTyping,
    stop_typing: stoppedTyping,
    message_seen: receipt,
    message_delivered: receipt,
    notification: notificationReceived,
    friend_online: presence,
    friend_offline: presence,
    connect_error: () => toast('Realtime is reconnecting.', 'error'),
  }).catch(() => toast('Realtime connection unavailable.', 'error'));
}

function bindShell() {
  document.querySelectorAll('[data-theme]').forEach(button => button.addEventListener('click', () => setTheme(button.dataset.theme)));
  byId('logout')?.addEventListener('click', logout);
  byId('notification-button')?.addEventListener('click', showNotifications);
  byId('menu-button')?.addEventListener('click', () => document.body.classList.toggle('mobile-nav-open'));
  byId('conversation-search')?.addEventListener('input', debounce((event) => {
    const term = event.target.value.trim().toLowerCase();
    document.querySelectorAll('[data-conversation]').forEach((row) => {
      row.hidden = !!term && !row.textContent.toLowerCase().includes(term);
    });
  }, 120));
}
async function logout(all = false) {
  try { if (all) await api.logoutAll(); else await api.logout(); } catch {}
  socket.disconnect();
  session.clear();
  location.replace('login.html');
}
async function loadNotifications() {
  try {
    const [items, unread] = await Promise.all([api.notifications(), api.notificationCount()]);
    state.notifications = items.data;
    renderNotificationBadge(unread.data?.count ?? state.notifications.filter(item => !item.isRead).length);
  } catch {}
}
function renderNotificationBadge(count = state.notifications.filter(item => !item.isRead).length) {
  const node = byId('notification-count');
  if (node) { node.textContent = count > 99 ? '99+' : count; node.hidden = !count; }
}
async function showNotifications() {
  const dialog = byId('notification-dialog');
  if (!dialog) return;
  dialog.innerHTML = `<div class="modal" role="dialog" aria-modal="true" aria-labelledby="notifications-title"><header><div><p class="eyebrow">Activity</p><h2 id="notifications-title">Notifications</h2></div><button class="text-button" data-close>Close</button></header><div class="modal-body">${state.notifications.length ? state.notifications.map(note => `<button class="notification-item ${note.isRead ? '' : 'unread'}" data-notification="${note.id}"><strong>${escapeHtml(note.title)}</strong><span>${escapeHtml(note.body)}</span><time>${relativeTime(note.createdAt)}</time></button>`).join('') : '<p class="empty-copy">You are all caught up.</p>'}</div></div>`;
  dialog.hidden = false;
  dialog.querySelector('[data-close]').onclick = () => dialog.hidden = true;
  dialog.querySelectorAll('[data-notification]').forEach(node => node.onclick = async () => {
    await api.readNotification(node.dataset.notification);
    state.notifications = state.notifications.map(item => item.id === node.dataset.notification ? { ...item, isRead: true } : item);
    renderNotificationBadge();
    showNotifications();
  });
}

function loginPage() {
  document.title = `Sign in · ${config.appName}`;
  const button = byId('google-login');
  const error = byId('login-error');
  button?.addEventListener('click', async () => {
    button.disabled = true;
    button.textContent = 'Opening Google account chooser…';
    try {
      const oauth = (await api.oauthUrl()).data;
      if (!oauth?.url || !oauth?.state) throw new Error('Google OAuth is not configured.');
      sessionStorage.setItem('mingle.google.oauth.state', oauth.state);
      window.location.assign(oauth.url);
    } catch (cause) {
      error.textContent = cause.message || 'Sign-in could not start.';
      error.hidden = false;
      button.disabled = false;
      button.textContent = 'Continue with Google';
    }
  });
}

async function loadChat() {
  try {
    state.conversations = (await api.conversations()).data;
    state.active = state.conversations.find(item => item.id === uiState.get().activeConversationId) || state.conversations[0] || null;
    renderChat();
    if (state.active) await loadHistory();
  } catch (error) {
    const list = byId('conversation-list');
    const main = byId('chat-panel');
    renderErrorState(list, error.message || 'Could not load conversations.', loadChat);
    if (main) renderErrorState(main, error.message || 'Could not load chat.', loadChat);
  }
}
function renderChat() {
  const list = byId('conversation-list');
  const main = byId('chat-panel');
  if (!list || !main) return;
  list.innerHTML = state.conversations.length ? state.conversations.map(conversation => {
    const person = memberFor(conversation);
    const unread = unreadFor(conversation);
    return `<button class="conversation-row ${conversation.id === state.active?.id ? 'active' : ''}" data-conversation="${conversation.id}">${avatar(person)}<span class="conversation-copy"><span><b>${escapeHtml(conversation.title || person?.displayName)}</b><time>${conversation.lastMessageTime ? relativeTime(conversation.lastMessageTime) : ''}</time></span><span><small>${escapeHtml(conversation.lastMessage || 'No messages yet')}</small>${unread ? `<em>${unread > 99 ? '99+' : unread}</em>` : ''}</span></span></button>`;
  }).join('') : `<div class="empty-list"><p>No conversations yet.</p><a class="button button-secondary" href="friends.html">Find people</a></div>`;
  list.querySelectorAll('[data-conversation]').forEach(button => button.onclick = async () => {
    state.active = state.conversations.find(item => item.id === button.dataset.conversation);
    uiState.update({ activeConversationId: state.active.id });
    state.messages = [];
    state.historyCursor = null;
    state.hasMore = false;
    renderChat();
    await loadHistory();
    document.body.classList.remove('mobile-nav-open');
  });
  if (!state.active) {
    main.innerHTML = `<section class="welcome"><p class="eyebrow">${escapeHtml(config.appName)}</p><h1>Your conversations, in one calm place.</h1><p>Choose a thread or find a friend to start chatting.</p><a class="button" href="friends.html">Find people</a></section>`;
    return;
  }
  const peer = memberFor(state.active);
  main.innerHTML = `<header class="chat-header"><button class="text-button mobile-only" id="back-to-list">Back</button>${avatar(peer)}<div><h1>${escapeHtml(state.active.title || peer?.displayName)}</h1><p id="presence-copy">${peer?.isOnline ? 'Online' : `Last active ${relativeTime(peer?.lastSeen)}`}</p></div><button class="text-button" id="show-pinned">Pinned</button></header><div id="message-scroller" class="message-scroller" aria-live="polite"><div id="history-sentinel" class="history-sentinel"></div><button id="load-history" class="load-history" ${state.hasMore ? '' : 'hidden'}>Load earlier messages</button><div id="message-list"></div><p id="typing-copy" class="typing-copy" hidden></p></div><form class="composer" id="composer"><div id="reply-preview"></div><div class="composer-box"><textarea id="message-input" rows="1" maxlength="10000" placeholder="Write a message" aria-label="Message"></textarea><button class="send-button" type="submit" aria-label="Send message">Send</button></div></form>`;
  byId('back-to-list')?.addEventListener('click', () => document.body.classList.add('mobile-nav-open'));
  byId('composer').addEventListener('submit', sendMessage);
  byId('message-input').addEventListener('keydown', composerKey);
  byId('message-input').addEventListener('input', debounce(emitTyping, 250));
  byId('message-input').addEventListener('blur', stopTyping);
  byId('load-history').onclick = () => loadHistory(true);
  byId('show-pinned').onclick = showPinned;
  renderMessages();
  initFileUpload();
}
async function loadHistory(prepend = false) {
  if (!state.active) return;
  const scroller = byId('message-scroller');
  const firstMessageBefore = prepend ? scroller?.querySelector('.message') : null;
  const oldScrollTop = scroller?.scrollTop || 0;
  const oldScrollHeight = scroller?.scrollHeight || 0;
  try {
    const response = await api.history(state.active.id, prepend ? state.historyCursor : undefined);
    const result = response.data;
    const meta = response.meta;
    state.messages = prepend ? [...result, ...state.messages] : result;
    state.historyCursor = meta?.nextCursor || null;
    state.hasMore = !!meta?.hasNext;
    renderMessages();
    if (prepend && scroller) {
      if (firstMessageBefore) {
        firstMessageBefore.scrollIntoView({ block: 'start' });
      } else {
        const heightDifference = scroller.scrollHeight - oldScrollHeight;
        scroller.scrollTop = oldScrollTop + heightDifference;
      }
    } else if (!prepend && state.messages.length) {
      const latest = state.messages[state.messages.length - 1];
      api.read(state.active.id, latest.id).catch(() => {});
      state.conversations = state.conversations.map((item) => item.id === state.active.id ? { ...item, members: item.members?.map((member) => member.userId === state.me.id ? { ...member, unreadCount: 0 } : member) } : item);
      requestAnimationFrame(() => { if (scroller) scroller.scrollTop = scroller.scrollHeight; });
    }
  } catch (error) {
    toast(error.message || 'Could not load messages.', 'error');
  }
}
function renderMessages() {
  const list = byId('message-list');
  if (!list) return;
  list.innerHTML = state.messages.map(message => messageMarkup(message)).join('');
  byId('load-history').hidden = !state.hasMore;
  list.querySelectorAll('[data-action]').forEach(button => button.onclick = () => messageAction(button.dataset.action, button.dataset.id));
  renderReply();
}
function attachmentMarkup(message) {
  return (message.attachments || []).map((item) => {
    const image = /image\/(jpeg|png|gif|webp|avif)/i.test(item.mimeType) || /\.(jpe?g|png|gif|webp|avif)(?:[?#].*)?$/i.test(item.url);
    return image
      ? `<a class="attachment" href="${escapeHtml(item.url)}" target="_blank" rel="noreferrer"><img class="shared-image" src="${escapeHtml(item.url)}" alt="${escapeHtml(item.fileName || 'Shared image')}" loading="lazy" referrerpolicy="no-referrer"></a>`
      : `<a class="file-attachment" href="${escapeHtml(item.url)}" target="_blank" rel="noreferrer"><span aria-hidden="true">↗</span><span>${escapeHtml(item.fileName || item.url)}</span></a>`;
  }).join('');
}
function messageMarkup(message) {
  const mine = message.senderId === state.me.id;
  const reactions = (message.reactions || []).map(item => `<button class="reaction" data-action="reaction" data-id="${message.id}" data-emoji="${escapeHtml(item.emoji)}">${escapeHtml(item.emoji)} ${item.count || 1}</button>`).join('');
  return `<article class="message ${mine ? 'mine' : ''}" id="message-${message.id}"><div class="bubble"><div class="message-actions" aria-label="Message actions"><button data-action="reply" data-id="${message.id}">Reply</button><button data-action="react" data-id="${message.id}">React</button><button data-action="forward" data-id="${message.id}">Forward</button>${mine ? `<button data-action="edit" data-id="${message.id}">Edit</button><button data-action="delete" data-id="${message.id}">Delete</button>` : ''}<button data-action="pin" data-id="${message.id}">Pin</button></div>${message.replyTo ? `<blockquote>${escapeHtml(message.replyTo.sender?.displayName || 'Message')}: ${escapeHtml(message.replyTo.content || '').slice(0, 110)}</blockquote>` : ''}<div class="message-content">${message.isDeleted ? '<i>This message was deleted.</i>' : richText(message.content)}</div>${attachmentMarkup(message)}${reactions ? `<div class="reactions">${reactions}</div>` : ''}<footer>${message.isEdited ? 'Edited · ' : ''}${formatTime(message.createdAt)}${mine ? `<span>${message.seenAt ? 'Seen' : message.deliveredAt ? 'Delivered' : 'Sent'}</span>` : ''}</footer></div></article>`;
}
async function messageAction(action, id) {
  const message = state.messages.find(item => item.id === id);
  if (!message) return;
  try {
    if (action === 'reply') { state.replyingTo = message; renderReply(); byId('message-input').focus(); }
    if (action === 'edit') { const content = prompt('Edit message', message.content); if (content?.trim()) { await api.edit(id, content.trim()); await reloadActive(); } }
    if (action === 'delete' && confirm('Delete this message?')) { await api.delete(id); await reloadActive(); }
    if (action === 'pin') { await api.pin(id); toast('Message pinned.'); }
    if (action === 'forward') { if (state.conversations.length < 2) return toast('Create another conversation before forwarding.', 'error'); const target = state.conversations.find((item) => item.id !== message.conversationId); await api.forward(id, target.id); toast('Message forwarded.'); }
    if (action === 'react' || action === 'reaction') { const emoji = action === 'reaction' ? document.querySelector(`[data-id="${id}"][data-emoji]`)?.dataset.emoji : prompt('Reaction (for example: 👍)'); if (emoji) { await api.react(id, emoji); await reloadActive(); } }
  } catch (error) { toast(error.message, 'error'); }
}
function renderReply() {
  const area = byId('reply-preview');
  if (!area) return;
  area.innerHTML = state.replyingTo ? `<div class="reply-preview">Replying to ${escapeHtml(state.replyingTo.sender.displayName)}<button id="cancel-reply" type="button">Cancel</button></div>` : '';
  byId('cancel-reply')?.addEventListener('click', () => { state.replyingTo = null; renderReply(); });
}
function composerKey(event) { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); byId('composer').requestSubmit(); } }
async function sendMessage(event) {
  event.preventDefault();
  const input = byId('message-input');
  const content = input.value.trim();
  if (!content || !state.active) return;
  const payload = { conversationId: state.active.id, content, type: 'TEXT', replyToId: state.replyingTo?.id };
  input.value = '';
  state.replyingTo = null;
  renderReply();
  stopTyping();
  try {
    const clientMessageId = crypto.randomUUID();
    if (socket.get()?.connected) {
      const message = await new Promise((resolve, reject) => {
        const timer = setTimeout(() => reject(new Error('Realtime send timed out.')), 12000);
        socket.emit('send_message', { ...payload, clientMessageId }, (result) => {
          clearTimeout(timer);
          if (result?.success) resolve(result.data);
          else reject(new Error(result?.error?.message || 'Message could not be sent.'));
        });
      });
      addMessage(message);
    } else {
      const message = (await api.send({ ...payload, clientMessageId })).data;
      addMessage(message);
    }
  } catch (error) { toast(error.message, 'error'); }
}
function emitTyping() { if (state.active && byId('message-input')?.value.trim()) socket.emit('typing', { conversationId: state.active.id }); }
function stopTyping() { if (state.active) socket.emit('stop_typing', { conversationId: state.active.id }); }
function addMessage(message) {
  if (state.messages.some(item => item.id === message.id)) return;
  state.messages.push(message);
  state.conversations = state.conversations.map(item => item.id === message.conversationId ? { ...item, lastMessage: message.content, lastMessageTime: message.createdAt, lastMessageSenderId: message.senderId } : item).sort((a, b) => new Date(b.lastMessageTime || 0) - new Date(a.lastMessageTime || 0));
  renderChat();
  requestAnimationFrame(() => { const scroller = byId('message-scroller'); if (scroller) scroller.scrollTop = scroller.scrollHeight; });
}
function received(message) {
  if (message.conversationId !== state.active?.id) {
    state.conversations = state.conversations.map((item) => item.id === message.conversationId ? { ...item, lastMessage: message.content, lastMessageTime: message.createdAt } : item);
    renderChat();
    return;
  }
  if (message.senderId !== state.me.id) {
    reloadActive();
    api.delivered(message.id).catch(() => {});
    api.seen(message.id, message.conversationId).catch(() => {});
    api.read(message.conversationId, message.id).catch(() => {});
  }
}
function startedTyping(payload) { if (payload.conversationId === state.active?.id && payload.userId !== state.me.id) { state.typing.add(payload.userId); renderTyping(); } }
function stoppedTyping(payload) { if (payload.conversationId === state.active?.id) { state.typing.delete(payload.userId); renderTyping(); } }
function renderTyping() { const node = byId('typing-copy'); if (node) { node.hidden = !state.typing.size; node.textContent = `${memberFor(state.active)?.displayName || 'Someone'} is typing…`; } }
function receipt(payload) { const message = state.messages.find(item => item.id === payload.messageId); if (message) { if (payload.userId) message.seenAt = new Date().toISOString(); else message.deliveredAt = new Date().toISOString(); renderMessages(); } }
function notificationReceived(notification) {
  if (!notification?.id || state.notifications.some(item => item.id === notification.id)) return;
  state.notifications = [notification, ...state.notifications];
  renderNotificationBadge();
  toast(notification.title || 'New notification');
}
function presence(payload) {
  state.conversations.forEach(conversation => conversation.members?.forEach(member => {
    if (member.userId === payload.userId) { member.user.isOnline = payload.isOnline; member.user.lastSeen = payload.lastSeen || new Date().toISOString(); }
  }));
  renderChat();
}
async function reloadActive() { if (!state.active) return; state.messages = []; state.historyCursor = null; await loadHistory(); }
async function showPinned() { if (!state.active) return; try { const result = await api.raw(`/api/messages/pinned/${state.active.id}`); toast(`${result.data.length || 0} pinned message${result.data.length === 1 ? '' : 's'}.`); } catch (error) { toast(error.message, 'error'); } }

async function loadFriends() {
  try {
    await Promise.all([api.friends(), api.pending(), api.outgoing(), api.blocked()]).then(([friends, pending, outgoing, blocked]) => {
      state.friends = friends.data;
      state.pending = pending.data;
      state.outgoing = outgoing.data;
      state.blocked = blocked.data;
    });
    renderFriends();
    bindFriends();
  } catch (error) {
    renderErrorState(byId('friends-content'), error.message || 'Could not load people.', loadFriends);
  }
}
function personRow(user, controls = '', note = '') {
  return `<article class="person-row">${avatar(user)}<div><b>${escapeHtml(user.displayName)}</b><p>@${escapeHtml(user.username)} · ${user.isOnline ? 'Online' : 'Offline'}${note ? ` · ${escapeHtml(note)}` : ''}</p></div><div class="row-actions">${controls}</div></article>`;
}
function renderFriends(results = null) {
  const container = byId('friends-content');
  if (!container) return;
  const search = results ? `<section><h2>Search results</h2>${results.length ? results.filter(item => item.id !== state.me.id).map(user => personRow(user, `<button class="button button-small" data-add="${user.id}">Add friend</button>`)).join('') : '<p class="empty-copy">No people found.</p>'}</section>` : '';
  container.innerHTML = `${search}<section><h2>Friend requests</h2>${state.pending?.length ? state.pending.map(request => personRow(request.sender, `<button class="button button-small" data-accept="${request.id}">Accept</button><button class="button button-ghost button-small" data-reject="${request.id}">Decline</button>`, 'sent a request')).join('') : '<p class="empty-copy">No pending requests.</p>'}</section><section><h2>Friends</h2>${state.friends?.length ? state.friends.map(user => personRow(user, `<button class="button button-ghost button-small" data-message="${user.id}">Message</button><button class="text-button" data-remove="${user.id}">Remove</button><button class="text-button" data-block="${user.id}">Block</button>`)).join('') : '<p class="empty-copy">Search for people to build your circle.</p>'}</section><section><h2>Sent requests</h2>${state.outgoing?.length ? state.outgoing.map(request => personRow(request.receiver, `<button class="text-button" data-cancel="${request.id}">Cancel</button>`)).join('') : '<p class="empty-copy">No outgoing requests.</p>'}</section><section><h2>Blocked</h2>${state.blocked?.length ? state.blocked.map(user => personRow(user, `<button class="text-button" data-unblock="${user.id}">Unblock</button>`)).join('') : ''}</section>`;
  bindFriendActions();
}
function bindFriends() {
  const input = byId('friend-search');
  if (!input) return;
  input.addEventListener('input', debounce(async () => {
    const term = input.value.trim();
    if (term.length < 2) return renderFriends();
    try { renderFriends((await api.searchUsers(term)).data); } catch (error) { toast(error.message, 'error'); }
  }, 300));
}
function bindFriendActions() {
  document.querySelectorAll('[data-add]').forEach(node => node.onclick = async () => { await api.friendRequest(node.dataset.add); toast('Friend request sent.'); await loadFriends(); });
  document.querySelectorAll('[data-accept]').forEach(node => node.onclick = async () => { await api.acceptRequest(node.dataset.accept); await loadFriends(); });
  document.querySelectorAll('[data-reject]').forEach(node => node.onclick = async () => { await api.rejectRequest(node.dataset.reject); await loadFriends(); });
  document.querySelectorAll('[data-cancel]').forEach(node => node.onclick = async () => { await api.cancelRequest(node.dataset.cancel); await loadFriends(); });
  document.querySelectorAll('[data-remove]').forEach(node => node.onclick = async () => { if (confirm('Remove this friend?')) { await api.removeFriend(node.dataset.remove); await loadFriends(); } });
  document.querySelectorAll('[data-block]').forEach(node => node.onclick = async () => { if (confirm('Block this user?')) { await api.block(node.dataset.block); await loadFriends(); } });
  document.querySelectorAll('[data-unblock]').forEach(node => node.onclick = async () => { await api.unblock(node.dataset.unblock); await loadFriends(); });
  document.querySelectorAll('[data-message]').forEach(node => node.onclick = async () => {
    const conversation = (await api.createConversation({ type: 'PRIVATE', participantIds: [node.dataset.message] })).data;
    uiState.update({ activeConversationId: conversation.id });
    location.href = 'chat.html';
  });
}

function profilePage() {
  const form = byId('profile-form');
  if (!form) return;
  form.displayName.value = state.me.displayName || '';
  form.username.value = state.me.username || '';
  form.avatar.value = state.me.avatar || '';
  form.bio.value = state.me.bio || '';
  form.addEventListener('submit', async event => {
    event.preventDefault();
    try {
      const user = (await api.updateMe(Object.fromEntries(new FormData(form)))).data;
      state.me = user;
      session.set({ ...session.get(), user });
      toast('Profile saved.');
    } catch (error) { toast(error.message, 'error'); }
  });
  byId('username')?.addEventListener('input', debounce(async event => {
    try { const result = (await api.usernameCheck(event.target.value)).data; byId('username-status').textContent = result.available ? 'Username available' : 'Username unavailable'; } catch {}
  }, 300));
}
function settingsPage() {
  profilePage();
  document.querySelectorAll('[data-theme]').forEach(button => button.onclick = () => setTheme(button.dataset.theme));
  byId('logout')?.addEventListener('click', () => logout(false));
  byId('logout-all')?.addEventListener('click', () => logout(true));
  document.querySelectorAll('.settings-tab').forEach(tab => tab.addEventListener('click', () => {
    document.querySelectorAll('.settings-tab').forEach(t => { t.classList.remove('active'); t.setAttribute('aria-selected', 'false'); });
    document.querySelectorAll('.settings-panel').forEach(p => { p.hidden = true; p.classList.remove('active'); });
    tab.classList.add('active');
    tab.setAttribute('aria-selected', 'true');
    const panel = byId(tab.getAttribute('aria-controls'));
    if (panel) { panel.hidden = false; panel.classList.add('active'); }
  }));
}

restore().then(() => { if (page === 'settings' || page === 'profile') settingsPage(); }).catch(error => { console.error(error); toast(error instanceof ApiError ? error.message : 'The application could not load.', 'error'); });