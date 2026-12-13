import { api } from './api';
import type {
  LoginRequest,
  RegisterRequest,
  AuthResponse,
  RegisterResponse,
} from '../types/auth';

export const authService = {
  login(credentials: LoginRequest) {
    return api.post<AuthResponse>('/auth/login', credentials);
  },

  register(data: RegisterRequest) {
    return api.post<RegisterResponse>('/auth/register', data);
  },

  refresh(refreshToken: string) {
    return api.post<{ success: boolean; data: { access_token: string } }>(
      '/auth/refresh',
      { refresh_token: refreshToken }
    );
  },
};
