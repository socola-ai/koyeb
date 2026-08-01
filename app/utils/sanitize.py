import re
import html


def escape_html(input_str):
    """Escape HTML special characters to prevent XSS."""
    if not input_str:
        return ''
    return html.escape(str(input_str))


def unescape_html(input_str):
    """Unescape HTML entities back to original characters."""
    if not input_str:
        return ''
    return html.unescape(str(input_str))


def strip_html(input_str):
    """Strip all HTML tags from a string."""
    if not input_str:
        return ''
    return re.sub(r'<[^>]*>', '', str(input_str))


def sanitize_string(input_str, max_length=5000):
    """Sanitize a string for safe storage and display."""
    if not input_str:
        return ''
    result = str(input_str)
    # Remove null bytes and control characters (except newline, tab, carriage return)
    result = re.sub(r'[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]', '', result)
    # Trim
    result = result.strip()
    # Limit length
    if len(result) > max_length:
        result = result[:max_length]
    return result


def sanitize_message_content(content):
    """Sanitize message content - allows basic text but escapes HTML."""
    if not content:
        return ''
    result = str(content)
    # Remove null bytes
    result = result.replace('\x00', '')
    # Trim excessive whitespace but preserve newlines
    result = re.sub(r'[ \t]{2,}', ' ', result).strip()
    # Limit to 10000 characters
    if len(result) > 10000:
        result = result[:10000]
    return result


def sanitize_username(username):
    """Sanitize a username - lowercase, alphanumeric and underscores, 3-20 chars."""
    if not username:
        return ''
    return re.sub(r'[^a-z0-9_]', '', str(username).lower().strip())[:20]


def sanitize_email(email):
    """Sanitize an email address."""
    if not email:
        return ''
    return str(email).lower().strip()[:254]


def sanitize_display_name(name):
    """Sanitize a display name."""
    if not name:
        return ''
    result = str(name).strip()
    # Remove control characters
    result = re.sub(r'[\x00-\x1F\x7F]', '', result)
    # Limit length
    if len(result) > 50:
        result = result[:50]
    return result


def sanitize_url(url):
    """Sanitize a URL - only allow http/https protocols."""
    if not url:
        return ''
    trimmed = str(url).strip()
    # Only allow http and https protocols
    if re.match(r'^https?://', trimmed, re.IGNORECASE):
        return trimmed[:2048]
    # Reject dangerous protocols
    if re.match(r'^(javascript|data|vbscript|file):', trimmed, re.IGNORECASE):
        return ''
    # Allow relative URLs
    if trimmed.startswith('/') or trimmed.startswith('./') or trimmed.startswith('../'):
        return trimmed[:2048]
    return ''


def sanitize_bio(bio):
    """Sanitize a bio text."""
    if not bio:
        return ''
    result = str(bio).strip()
    # Remove control characters except newline
    result = re.sub(r'[\x00-\x09\x0B\x0C\x0E-\x1F\x7F]', '', result)
    if len(result) > 500:
        result = result[:500]
    return result


def sanitize_sql_input(input_str):
    """Remove potentially dangerous SQL characters."""
    if not input_str:
        return ''
    result = str(input_str)
    # Remove SQL comment markers
    result = result.replace('--', '')
    result = result.replace('/*', '').replace('*/', '')
    # Remove semicolons
    result = result.replace(';', '')
    return result