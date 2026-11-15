export interface Friendship {
  id: number;
  requester_id: number;
  addressee_id: number;
  status: 'pending' | 'accepted' | 'declined' | 'blocked';
  created_at: string;
}

export interface Message {
  id: number;
  event_id: number;
  sender_id: number;
  body: string;
  created_at: string;
}

export interface TrustScore {
  user_id: number;
  score: number;
  updated_at: string | null;
}

export interface Feedback {
  id: number;
  reviewer_id: number;
  reviewee_id: number;
  event_id: number;
  score: number;
  created_at: string;
}

export interface UserProfile {
  id: number;
  username: string;
  email: string;
  created_at: string;
  favourite_sport?: string | null;
  avatar_url?: string | null;
}
