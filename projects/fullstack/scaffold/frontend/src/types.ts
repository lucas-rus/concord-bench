/** Shared frontend domain types for PulseBoard. */

export interface HealthResponse {
  status: string;
  service: string;
}

export interface Project {
  id: number;
  key: string;
  name: string;
  description: string;
  created_at: string;
}
