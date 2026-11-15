import { api } from './api';
import type { UserProfile } from '../types/social';

interface ApiResponse<T> {
  success: boolean;
  data: T;
}

export const userService = {
  getUser(userId: number) {
    return api.get<ApiResponse<UserProfile>>(`/io/users/${userId}`);
  },

  getUserByUsername(username: string) {
    return api.get<ApiResponse<UserProfile>>(`/io/users/by-username/${username}`);
  },

  updateUser(userId: number, data: { username?: string; favourite_sport?: string | null; avatar_url?: string | null }) {
    return api.put<ApiResponse<UserProfile>>(`/io/users/${userId}`, data);
  },
};
