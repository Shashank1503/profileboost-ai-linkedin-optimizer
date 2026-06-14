// Shapes mirror the backend's Pydantic schemas (app/schemas.py).

export interface Experience {
  title: string;
  company: string;
  start?: string;
  end?: string;
  description?: string;
}

export interface Education {
  school: string;
  degree: string;
  field?: string;
  year?: string;
}

export interface ProfileImport {
  headline: string;
  about: string;
  location: string;
  experiences: Experience[];
  educations: Education[];
  skills: string[];
}

export interface Gap {
  field: string;
  severity: "high" | "medium" | "low";
  message: string;
}

export interface CandidateProfile extends ProfileImport {
  certifications: string[];
  target_roles: string[];
  career_goals: string;
}

export interface ProfileResponse {
  profile: CandidateProfile;
  gaps: Gap[];
}

export interface IntakeQuestion {
  field: string;
  question: string;
}

export interface IntakeStartResponse {
  session_id: number;
  question: IntakeQuestion | null;
  done: boolean;
}

export interface IntakeAnswerResponse {
  question: IntakeQuestion | null;
  done: boolean;
}

export type RecommendationAction =
  | "add"
  | "replace"
  | "enhance"
  | "remove"
  | "keep";

export interface Recommendation {
  id: string;
  section: string;
  action: RecommendationAction;
  issue: string;
  suggestion: string;
  original_suggestion: string;
  rationale: string;
  priority: "high" | "medium" | "low";
  discoverability_impact: "high" | "medium" | "low" | "none";
}

export interface RefineMessage {
  role: "user" | "assistant";
  content: string;
}

export interface RefineResponse {
  recommendation: Recommendation;
  thread: RefineMessage[];
}

export interface RefineThread {
  recommendation: Recommendation;
  thread: RefineMessage[];
}

export interface RecommendationReport {
  recommendations: Recommendation[];
}

export interface HealthResponse {
  status: string;
  llm_provider: string;
  llm_model: string;
}
