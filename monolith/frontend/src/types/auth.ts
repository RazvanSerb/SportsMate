export interface User {
  id: number;
  username: string;
  email: string;
  avatar_url?: string | null;
}

export interface LoginRequest {
  username: string;
  password: string;
}

export interface RegisterRequest {
  username: string;
  email: string;
  password: string;
}

export interface AuthResponse {
  success: boolean;
  data: {
    access_token: string;
    refresh_token: string;
    user: User;
  };
}

export interface RegisterResponse {
  success: boolean;
  data: User;
}

export interface ApiError {
  success: false;
  error: string;
}
