import { isImageUrl, isGifUrl, extractUrls, detectAttachmentMetadata } from '../../../backend/node/src/utils/imageDetection';

describe('Image URL Detection', () => {
  it('should detect jpg URLs', () => {
    expect(isImageUrl('https://example.com/image.jpg')).toBe(true);
  });
  it('should detect png URLs', () => {
    expect(isImageUrl('https://example.com/photo.png')).toBe(true);
  });
  it('should detect gif URLs', () => {
    expect(isImageUrl('https://example.com/anim.gif')).toBe(true);
  });
  it('should detect webp URLs', () => {
    expect(isImageUrl('https://example.com/pic.webp')).toBe(true);
  });
  it('should not detect non-image URLs', () => {
    expect(isImageUrl('https://example.com/doc.pdf')).toBe(false);
  });
  it('should detect Google Drive URLs', () => {
    expect(isImageUrl('https://drive.google.com/file/d/abc123/view')).toBe(true);
  });
});

describe('GIF Detection', () => {
  it('should detect gif URLs', () => {
    expect(isGifUrl('https://example.com/anim.gif')).toBe(true);
  });
  it('should not detect non-gif URLs', () => {
    expect(isGifUrl('https://example.com/image.jpg')).toBe(false);
  });
});

describe('URL Extraction', () => {
  it('should extract URLs from text', () => {
    const urls = extractUrls('Check https://example.com and https://test.org/image.png');
    expect(urls).toHaveLength(2);
  });
  it('should return empty for no URLs', () => {
    expect(extractUrls('no urls here')).toEqual([]);
  });
});

describe('Attachment Metadata', () => {
  it('should detect direct source', () => {
    const meta = detectAttachmentMetadata('https://example.com/image.jpg');
    expect(meta.source).toBe('direct');
    expect(meta.isImage).toBe(true);
  });
  it('should detect google-drive source', () => {
    const meta = detectAttachmentMetadata('https://drive.google.com/file/d/abc123/view');
    expect(meta.source).toBe('google-drive');
  });
  it('should detect github-raw source', () => {
    const meta = detectAttachmentMetadata('https://raw.githubusercontent.com/user/repo/main/file.png');
    expect(meta.source).toBe('github-raw');
  });
});
