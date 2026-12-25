// frontend/src/tests/authUtils.test.js
import { describe, it, expect } from 'vitest';
import {
  extractErrorMessage,
  getSafeNextPath,
  safeParseJSON,
  validatePasswordRules,
} from '../utils/auth';

describe('utils/auth', () => {
  describe('getSafeNextPath', () => {
    it('allows valid internal paths and preserves query strings', () => {
      expect(getSafeNextPath('/products')).toBe('/products');
      expect(getSafeNextPath('/invoices/42?tab=payments')).toBe('/invoices/42?tab=payments');
    });

    it('blocks open redirects and auth loops', () => {
      expect(getSafeNextPath('//evil.com')).toBe('/');
      expect(getSafeNextPath('https://evil.com/phish')).toBe('/');
      expect(getSafeNextPath('/\\evil.com')).toBe('/');
      expect(getSafeNextPath('/login')).toBe('/');
      expect(getSafeNextPath('/signup?ref=foo')).toBe('/');
      expect(getSafeNextPath('')).toBe('/');
      expect(getSafeNextPath(null)).toBe('/');
    });
  });

  describe('validatePasswordRules', () => {
    it('accepts strong password within 72 UTF-8 bytes', () => {
      const res = validatePasswordRules('StrongPass123');
      expect(res.valid).toBe(true);
      expect(res.error).toBe('');
    });

    it('rejects weak passwords missing length, upper, lower, or digit', () => {
      expect(validatePasswordRules('Short1A').valid).toBe(false);
      expect(validatePasswordRules('lowercase123').valid).toBe(false);
      expect(validatePasswordRules('UPPERCASE123').valid).toBe(false);
      expect(validatePasswordRules('NoDigitsHere').valid).toBe(false);
    });

    it('rejects passwords exceeding 72 UTF-8 bytes including multibyte chars', () => {
      // 20 4-byte emoji chars + valid ASCII = > 72 UTF-8 bytes while length < 72
      const multibyte = `Aa1${'😀'.repeat(18)}`;
      expect(multibyte.length).toBeLessThan(72);
      const res = validatePasswordRules(multibyte);
      expect(res.maxBytes).toBe(false);
      expect(res.valid).toBe(false);
      expect(res.error).toMatch(/72 utf-8 bytes/i);
    });
  });

  describe('safeParseJSON', () => {
    it('parses valid JSON and safely returns null on malformed input', () => {
      expect(safeParseJSON('{"name":"Acme"}')).toEqual({ name: 'Acme' });
      expect(safeParseJSON('{not-valid-json')).toBeNull();
      expect(safeParseJSON('')).toBeNull();
      expect(safeParseJSON(undefined)).toBeNull();
    });
  });

  describe('extractErrorMessage', () => {
    it('formats string details, validation arrays, timeout, network, and 5xx safely', () => {
      expect(extractErrorMessage({ response: { status: 400, data: { detail: 'Bad SKU' } } })).toBe('Bad SKU');
      expect(
        extractErrorMessage({
          response: {
            status: 422,
            data: { detail: [{ msg: 'Invalid email' }, { msg: 'Too short' }] },
          },
        })
      ).toBe('Invalid email Too short');
      expect(extractErrorMessage({ code: 'ECONNABORTED' })).toMatch(/timed out/i);
      expect(extractErrorMessage({ message: 'Network Error' })).toMatch(/unable to reach/i);
      expect(extractErrorMessage({ response: { status: 500, data: { obj: { a: 1 } } } })).toMatch(/server error/i);
    });
  });
});
