// All backend services are reachable through the Kong gateway under the /api
// prefix. This keeps API paths (e.g. /api/events) from colliding with the
// SPA's own routes (e.g. /events) so a full page refresh on any frontend
// route falls through to nginx and serves index.html instead of being
// intercepted by Kong's JWT plugin.
const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api';

class ApiClient {
  private refreshing: Promise<boolean> | null = null;

  private getToken(): string | null {
    return sessionStorage.getItem('access_token');
  }

  // Concurrent requests share a single refresh call.
  private refreshAccessToken(): Promise<boolean> {
    if (!this.refreshing) {
      this.refreshing = fetch(`${API_BASE_URL}/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: sessionStorage.getItem('refresh_token') }),
      })
        .then(async (res) => {
          if (!res.ok) return false;
          sessionStorage.setItem('access_token', (await res.json()).data.access_token);
          return true;
        })
        .catch(() => false)
        .finally(() => {
          this.refreshing = null;
        });
    }
    return this.refreshing;
  }

  private async request<T>(
    endpoint: string,
    options: RequestInit = {},
    retry = true
  ): Promise<T> {
    const token = this.getToken();
    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
      ...(options.headers as Record<string, string>),
    };

    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }

    const response = await fetch(`${API_BASE_URL}${endpoint}`, {
      ...options,
      headers,
    });

    if (response.status === 401 && token && retry && !endpoint.startsWith('/auth/')) {
      if (await this.refreshAccessToken()) {
        return this.request<T>(endpoint, options, false);
      }
      sessionStorage.removeItem('access_token');
      sessionStorage.removeItem('refresh_token');
      sessionStorage.removeItem('user');
      window.location.assign('/login');
    }

    const data = await response.json();

    if (!response.ok) {
      throw {
        status: response.status,
        message: data.error || 'An unexpected error occurred',
      };
    }

    return data;
  }

  get<T>(endpoint: string) {
    return this.request<T>(endpoint, { method: 'GET' });
  }

  post<T>(endpoint: string, body: unknown) {
    return this.request<T>(endpoint, {
      method: 'POST',
      body: JSON.stringify(body),
    });
  }

  put<T>(endpoint: string, body: unknown) {
    return this.request<T>(endpoint, {
      method: 'PUT',
      body: JSON.stringify(body),
    });
  }

  delete<T>(endpoint: string) {
    return this.request<T>(endpoint, { method: 'DELETE' });
  }

  patch<T>(endpoint: string, body: unknown) {
    return this.request<T>(endpoint, {
      method: 'PATCH',
      body: JSON.stringify(body),
    });
  }
}

export const api = new ApiClient();
