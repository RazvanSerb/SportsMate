import { api } from './api';
import type { UserProfile } from '../types/social';

interface ApiResponse<T> {
  success: boolean;
  data: T;
}

export const userService = {
  getUser(userId: number, eventId?: number) {
    return api.get<ApiResponse<UserProfile>>(`/users/${userId}${eventId ? `?event_id=${eventId}` : ''}`);
  },

  updateUser(userId: number, data: { username?: string; favourite_sport?: string | null; avatar_url?: string | null }) {
    return api.put<ApiResponse<UserProfile>>(`/users/${userId}`, data);
  },
};
