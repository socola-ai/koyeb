import { config } from './config.js';
import { session } from './store.js';
import { toast } from './ui.js';

const API_BASE = config.apiBase;
const UPLOAD_TIMEOUT = 60000; // 60s for uploads

/**
 * Resolve a possibly-relative upload URL into an absolute URL that the
 * frontend can use in <img src>, <a href>, etc.
 */
function resolveUrl(url) {
  if (!url) return url;
  if (/^https?:\/\//i.test(url)) return url;
  return `${API_BASE}${url.startsWith('/') ? '' : '/'}${url}`;
}

export function initFileUpload() {
  const composer = document.getElementById('composer');
  if (!composer) return;

  // Avoid double-initialising if renderChat runs again.
  if (composer.dataset.fileUploadReady === '1') return;
  composer.dataset.fileUploadReady = '1';

  const fileInput = document.createElement('input');
  fileInput.type = 'file';
  fileInput.id = 'file-input';
  fileInput.style.display = 'none';
  fileInput.multiple = true;
  fileInput.accept = 'image/*,video/*,.pdf,.doc,.docx,.txt,.zip,.rar,.7z';

  const attachBtn = document.createElement('button');
  attachBtn.type = 'button';
  attachBtn.className = 'attach-button';
  attachBtn.innerHTML = '+';
  attachBtn.title = 'Attach file';
  attachBtn.setAttribute('aria-label', 'Attach file');
  attachBtn.style.cssText = 'background:none;border:none;font-size:24px;cursor:pointer;padding:0 8px;color:inherit;';

  const composerBox = composer.querySelector('.composer-box');
  if (composerBox) {
    composerBox.insertBefore(attachBtn, composerBox.firstChild);
    composerBox.appendChild(fileInput);
  }

  attachBtn.addEventListener('click', () => fileInput.click());

  fileInput.addEventListener('change', async () => {
    const files = fileInput.files;
    if (!files || files.length === 0) return;

    for (const file of files) {
      await uploadAndSend(file);
    }
    fileInput.value = '';
  });
}

async function uploadAndSend(file) {
  const token = session.get()?.accessToken;
  if (!token) {
    toast('You must be signed in to upload files.', 'error');
    return;
  }

  const formData = new FormData();
  formData.append('file', file);

  // Show a lightweight loading indicator on the attach button.
  const attachBtn = document.querySelector('.attach-button');
  const originalLabel = attachBtn?.innerHTML;
  if (attachBtn) {
    attachBtn.disabled = true;
    attachBtn.innerHTML = '…';
    attachBtn.title = `Uploading ${file.name}…`;
  }

  try {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), UPLOAD_TIMEOUT);
    let response;
    try {
      response = await fetch(`${API_BASE}/api/files/upload`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
        body: formData,
        signal: controller.signal,
      });
    } finally {
      clearTimeout(timeout);
    }

    const body = await response.json().catch(() => null);

    if (!response.ok || !body?.success || !body?.data?.url) {
      const message =
        body?.error?.message ||
        `Upload failed (${response.status})`;
      toast(message, 'error');
      return;
    }

    // Sanity CDN returns an absolute URL already; keep it as-is.
    const fileUrl = body.data.url;
    const mime = body.data.mimeType || file.type || 'application/octet-stream';
    const fileName = body.data.fileName || file.name;
    const isImage = mime.startsWith('image/');
    const isVideo = mime.startsWith('video/');

    const messageInput = document.getElementById('message-input');
    if (!messageInput) {
      toast('Could not find the message composer.', 'error');
      return;
    }

    // For images we put the URL directly in the content so the existing
    // richText renderer displays it inline. For other file types we send a
    // short label plus the link so the recipient can open/download it.
    if (isImage) {
      messageInput.value = fileUrl;
    } else if (isVideo) {
      messageInput.value = `🎬 ${fileName}\n${fileUrl}`;
    } else {
      messageInput.value = `📎 ${fileName}\n${fileUrl}`;
    }

    const composer = document.getElementById('composer');
    if (composer) composer.requestSubmit();

    toast(`File uploaded: ${file.name}`);
  } catch (error) {
    toast('File upload failed. Please check your connection and try again.', 'error');
  } finally {
    if (attachBtn) {
      attachBtn.disabled = false;
      attachBtn.innerHTML = originalLabel || '+';
      attachBtn.title = 'Attach file';
    }
  }
}