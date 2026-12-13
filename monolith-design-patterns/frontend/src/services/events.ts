import { api } from './api';
import type { Event, EventWithMembership, Participant, CreateEventRequest } from '../types/event';

interface ApiResponse<T> {
  success: boolean;
  data: T;
}

export const eventService = {
  listPublicEvents(filters?: { sport?: string; location?: string; from?: string; to?: string }) {
    const params = new URLSearchParams();
    params.set('visibility', 'public');
    params.set('status', 'open');
    if (filters?.sport) params.set('sport', filters.sport);
    if (filters?.location) params.set('location', filters.location);
    if (filters?.from) params.set('from', filters.from);
    if (filters?.to) params.set('to', filters.to);
    return api.get<ApiResponse<Event[]>>(`/events?${params.toString()}`);
  },

  getRecommendedEvents() {
    return api.get<{ success: boolean; data: Event[]; meta: { favourite_sport: string | null; count: number } }>('/events/recommended');
  },

  getEvent(id: number) {
    return api.get<ApiResponse<Event>>(`/events/${id}`);
  },

  createEvent(data: CreateEventRequest) {
    return api.post<ApiResponse<Event>>('/events', data);
  },

  updateEvent(id: number, data: Partial<Event>) {
    return api.put<ApiResponse<Event>>(`/events/${id}`, data);
  },

  deleteEvent(id: number) {
    return api.delete<ApiResponse<{ id: number }>>(`/events/${id}`);
  },

  joinEvent(eventId: number, userId: number, status: string = 'confirmed') {
    return api.post<ApiResponse<Participant>>(`/events/${eventId}/join`, {
      user_id: userId,
      status,
    });
  },

  joinPrivateEvent(code: string) {
    return api.post<ApiResponse<Participant>>(`/events/join-private`, {
      private_code: code,
    });
  },

  leaveEvent(eventId: number, _userId: number) {
    return api.delete<ApiResponse<{ event_id: number; user_id: number }>>(
      `/events/${eventId}/leave`
    );
  },

  approveParticipant(eventId: number, userId: number) {
    return api.post<ApiResponse<Participant>>(
      `/events/${eventId}/approve/${userId}`,
      {}
    );
  },

  rejectParticipant(eventId: number, userId: number) {
    return api.post<ApiResponse<Participant>>(
      `/events/${eventId}/reject/${userId}`,
      {}
    );
  },

  kickParticipant(eventId: number, userId: number) {
    return api.delete<ApiResponse<{ event_id: number; user_id: number }>>(
      `/events/${eventId}/kick/${userId}`
    );
  },

  markAttendance(eventId: number, attendance: Record<number, boolean>) {
    return api.post<ApiResponse<{ event_id: number; applied: number; failures: unknown[] }>>(
      `/events/${eventId}/attendance`,
      { attendance }
    );
  },

  startEvent(eventId: number) {
    return api.post<ApiResponse<Event>>(`/events/${eventId}/start`, {});
  },

  completeEvent(eventId: number, attendance?: Record<number, boolean>) {
    return api.post<ApiResponse<Event>>(
      `/events/${eventId}/complete`,
      attendance ? { attendance } : {}
    );
  },

  getParticipants(eventId: number) {
    return api.get<ApiResponse<Participant[]>>(`/events/${eventId}/participants`);
  },

  getUserEvents(userId: number) {
    return api.get<ApiResponse<EventWithMembership[]>>(`/events?mine=true&user_id=${userId}`);
  },
};
