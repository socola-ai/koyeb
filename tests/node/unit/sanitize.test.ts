import { sanitizeUsername, sanitizeEmail, sanitizeString, sanitizeUrl, stripHtml } from '../../../backend/node/src/utils/sanitize';

describe('Sanitization', () => {
  it('should sanitize username to lowercase', () => {
    expect(sanitizeUsername('JohnDoe')).toBe('johndoe');
  });
  it('should remove special chars from username', () => {
    expect(sanitizeUsername('john@doe!')).toBe('johndoe');
  });
  it('should limit username length', () => {
    expect(sanitizeUsername('a'.repeat(25)).length).toBe(20);
  });
  it('should sanitize email to lowercase', () => {
    expect(sanitizeEmail('John@Example.COM')).toBe('john@example.com');
  });
  it('should strip HTML tags', () => {
    expect(stripHtml('<script>alert(1)</script>')).toBe('alert(1)');
  });
  it('should reject javascript URLs', () => {
    expect(sanitizeUrl('javascript:alert(1)')).toBe('');
  });
  it('should accept https URLs', () => {
    expect(sanitizeUrl('https://example.com')).toBe('https://example.com');
  });
  it('should sanitize string and trim', () => {
    expect(sanitizeString('  hello  ')).toBe('hello');
  });
});
