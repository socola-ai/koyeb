from app.logger import logger
from app.errors import BadRequestError

IMAGE_EXTENSIONS = {'.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png', '.gif': 'image/gif', '.webp': 'image/webp', '.avif': 'image/avif', '.svg': 'image/svg+xml'}
VIDEO_EXTENSIONS = {'.mp4': 'video/mp4', '.webm': 'video/webm', '.ogg': 'video/ogg', '.mov': 'video/quicktime', '.avi': 'video/x-msvideo', '.mkv': 'video/x-matroska', '.m4v': 'video/x-m4v'}


def _extension_of(url, fallback=''):
    if not url:
        return fallback
    path = url.lower().split('?', 1)[0].rstrip('/')
    dot = path.rfind('.')
    if dot != -1:
        return path[dot:]
    return fallback


def _mime_type_for(url, existing_mime=None):
    ext = _extension_of(url)
    if ext in IMAGE_EXTENSIONS:
        return IMAGE_EXTENSIONS[ext]
    if ext in VIDEO_EXTENSIONS:
        return VIDEO_EXTENSIONS[ext]
    if existing_mime and existing_mime.startswith(('image/', 'video/', 'application/pdf')):
        return existing_mime
    return 'application/octet-stream'


class UploadService:
    def detect_metadata(self, url, mime_type=None):
        if not url:
            raise BadRequestError("Invalid URL")
        lowered = url.lower()
        ext = _extension_of(url)
        is_image = ext in IMAGE_EXTENSIONS
        is_video = ext in VIDEO_EXTENSIONS
        is_gif = lowered.endswith('.gif')
        source = 'unknown'
        if 'drive.google.com' in lowered or 'docs.google.com' in lowered:
            source = 'google-drive'
        elif 'r2.cloudflarestorage.com' in lowered or 'cloudflare' in lowered:
            source = 'cloudflare-r2'
        elif 'raw.githubusercontent.com' in lowered:
            source = 'github-raw'
        elif is_image or is_video:
            source = 'direct'
        mime = _mime_type_for(url, mime_type)
        return {
            'url': url,
            'mimeType': mime,
            'fileName': url.split('/')[-1].split('?')[0] or url,
            'isImage': is_image,
            'isGif': is_gif,
            'isVideo': is_video,
            'isFile': not is_image and not is_video,
            'source': source,
        }

    def detect_media_in_content(self, content):
        import re
        if not content:
            return {'hasImages': False, 'hasGifs': False, 'hasVideos': False, 'hasFiles': False, 'urls': [], 'imageUrls': [], 'metadata': []}
        urls = re.findall(r'https?://[^\s<>"\'()]+', content)
        unique_urls = list(dict.fromkeys(u.rstrip('.,;:!?') for u in urls))
        metadata = [self.detect_metadata(u) for u in unique_urls]
        return {
            'hasImages': any(m['isImage'] for m in metadata),
            'hasGifs': any(m['isGif'] for m in metadata),
            'hasVideos': any(m['isVideo'] for m in metadata),
            'hasFiles': any(m['isFile'] for m in metadata),
            'urls': unique_urls,
            'imageUrls': [m['url'] for m in metadata if m['isImage']],
            'metadata': metadata,
        }


upload_service = UploadService()
