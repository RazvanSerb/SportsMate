export interface Event {
  id: number;
  owner_id: number;
  sport: string;
  location: string;
  start_time: string;
  end_time: string;
  max_players: number;
  visibility: 'public' | 'private';
  private_code: string | null;
  status: 'open' | 'in_progress' | 'completed' | 'cancelled';
  created_at: string;
  confirmed_count?: number;
  participants?: Participant[];
}

export interface EventWithMembership extends Event {
  membership: 'owner' | 'confirmed' | 'pending' | 'rejected';
}

export interface Participant {
  event_id: number;
  user_id: number;
  role: string;
  status: 'pending' | 'confirmed' | 'rejected' | 'attended' | 'no_show';
  joined_at: string;
  is_friend?: boolean;
  is_self?: boolean;
}

export interface CreateEventRequest {
  owner_id: number;
  sport: string;
  location: string;
  start_time: string;
  end_time: string;
  max_players: number;
  visibility: 'public' | 'private';
  private_code?: string;
}
