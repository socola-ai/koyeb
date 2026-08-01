import { usernameSchema, isValidUuid } from '../../../backend/node/src/utils/validation';

describe('Username Validation', () => {
  it('should accept valid usernames', () => {
    expect(usernameSchema.safeParse('john').success).toBe(true);
    expect(usernameSchema.safeParse('john_doe').success).toBe(true);
    expect(usernameSchema.safeParse('user123').success).toBe(true);
  });
  it('should reject short usernames', () => {
    expect(usernameSchema.safeParse('ab').success).toBe(false);
  });
  it('should reject long usernames', () => {
    expect(usernameSchema.safeParse('a'.repeat(21)).success).toBe(false);
  });
  it('should reject uppercase', () => {
    expect(usernameSchema.safeParse('John').success).toBe(false);
  });
  it('should reject special chars', () => {
    expect(usernameSchema.safeParse('john@doe').success).toBe(false);
  });
});

describe('UUID Validation', () => {
  it('should accept valid UUID', () => {
    expect(isValidUuid('550e8400-e29b-41d4-a716-446655440000')).toBe(true);
  });
  it('should reject invalid UUID', () => {
    expect(isValidUuid('not-a-uuid')).toBe(false);
  });
});
