import { api } from './api';
import type { TrustScore, Feedback } from '../types/social';

interface ApiResponse<T> {
  success: boolean;
  data: T;
}

export const trustService = {
  getTrustScore(userId: number) {
    return api.get<ApiResponse<TrustScore>>(`/trust-scores/${userId}`);
  },

  submitFeedback(data: {
    reviewer_id: number;
    reviewee_id: number;
    event_id: number;
    score: number;
  }) {
    return api.post<ApiResponse<Feedback>>('/trust-scores/feedback', data);
  },

  getUserFeedback(userId: number) {
    return api.get<ApiResponse<Feedback[]>>(`/io/feedback/${userId}`);
  },

  getReviewerFeedback(reviewerId: number, eventId?: number) {
    const qs = eventId ? `?event_id=${eventId}` : '';
    return api.get<ApiResponse<Feedback[]>>(`/io/feedback/by-reviewer/${reviewerId}${qs}`);
  },

  recalculate(userId: number) {
    return api.post<ApiResponse<TrustScore>>(`/trust-scores/${userId}/recalculate`, {});
  },
};
