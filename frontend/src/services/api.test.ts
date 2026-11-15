import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from './api';

class MemoryStorage {
  private store = new Map<string, string>();
  getItem(k: string) { return this.store.get(k) ?? null; }
  setItem(k: string, v: string) { this.store.set(k, v); }
  removeItem(k: string) { this.store.delete(k); }
  clear() { this.store.clear(); }
}

describe('ApiClient', () => {
  beforeEach(() => {
    (globalThis as unknown as { sessionStorage: MemoryStorage }).sessionStorage =
      new MemoryStorage();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('attaches the bearer token when present', async () => {
    sessionStorage.setItem('access_token', 'tok-123');
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ success: true, data: { id: 1 } }),
    });
    vi.stubGlobal('fetch', fetchMock);

    const result = await api.get<{ data: { id: number } }>('/io/users/1');
    expect(result.data.id).toBe(1);

    const [, init] = fetchMock.mock.calls[0];
    expect(init.headers['Authorization']).toBe('Bearer tok-123');
    expect(init.method).toBe('GET');
  });

  it('omits the Authorization header when no token is set', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true, status: 200, json: async () => ({ success: true }),
    });
    vi.stubGlobal('fetch', fetchMock);

    await api.get('/auth/anything');
    const [, init] = fetchMock.mock.calls[0];
    expect(init.headers['Authorization']).toBeUndefined();
  });

  it('throws an object with status and message on non-OK responses', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: false,
      status: 401,
      json: async () => ({ error: 'invalid credentials' }),
    }));

    await expect(api.post('/auth/login', { username: 'x', password: 'y' }))
      .rejects.toMatchObject({ status: 401, message: 'invalid credentials' });
  });

  it('serializes the body as JSON for POST/PUT/PATCH', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true, status: 200, json: async () => ({ success: true }),
    });
    vi.stubGlobal('fetch', fetchMock);

    await api.post('/events', { name: 'x' });
    const [, init] = fetchMock.mock.calls[0];
    expect(init.method).toBe('POST');
    expect(init.body).toBe(JSON.stringify({ name: 'x' }));
    expect(init.headers['Content-Type']).toBe('application/json');
  });
});
