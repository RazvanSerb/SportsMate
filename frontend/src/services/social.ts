import { api } from './api';
import type { Friendship, Message } from '../types/social';

interface ApiResponse<T> {
  success: boolean;
  data: T;
}

export const socialService = {
  getFriendships(userId: number) {
    return api.get<ApiResponse<Friendship[]>>(`/friendships?user_id=${userId}`);
  },

  sendFriendRequest(requesterId: number, addresseeId: number) {
    return api.post<ApiResponse<Friendship>>('/friendships/request', {
      requester_id: requesterId,
      addressee_id: addresseeId,
    });
  },

  acceptFriendRequest(friendshipId: number) {
    return api.post<ApiResponse<Friendship>>(`/friendships/${friendshipId}/accept`, {});
  },

  removeFriend(friendshipId: number) {
    return api.delete<ApiResponse<{ id: number }>>(`/friendships/${friendshipId}`);
  },

  getMessages(eventId: number, after?: number) {
    const params = new URLSearchParams();
    params.set('channel', String(eventId));
    if (after !== undefined) params.set('after', String(after));
    return api.get<ApiResponse<Message[]>>(`/messages?${params.toString()}`);
  },

  sendMessage(eventId: number, senderId: number, body: string) {
    return api.post<ApiResponse<Message>>('/messages', {
      event_id: eventId,
      sender_id: senderId,
      body,
    });
  },
};
