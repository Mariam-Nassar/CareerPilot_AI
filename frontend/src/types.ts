export type Career = 'AI Engineer' | 'Data Scientist' | 'Data Analyst'
export type Experience = 'beginner' | 'intermediate' | 'advanced'
export type PageKey = 'overview' | 'analysis' | 'roadmap' | 'resources' | 'advisor' | 'progress' | 'workflows' | 'settings'

export interface Profile {
  profile_id: string
  target_career: Career
  current_skills: string[]
  experience_level: Experience
  created_at: string
  updated_at: string
}
export interface Account { account_id: string; full_name: string; email: string }
export interface Resource { title: string; skill: string; provider?: string; type?: string; difficulty?: string; url: string; description?: string; roadmap_status: string }
export interface RoadmapStep {
  step_number: number; skill: string; priority: string; status: 'not_started' | 'in_progress' | 'completed'
  prerequisites: string[]; objective: string; practice_activity: string; resources: Resource[]
}
export interface Roadmap { roadmap_id: string; target_career: Career; coverage_percent: number; steps: RoadmapStep[]; missing_skills: string[] }
export interface Analysis {
  career: { title: Career; description: string; required_skills: string[] }
  analysis: { matched_skills: string[]; missing_skills: string[]; additional_skills: string[]; total_required_skills: number }
  coverage: { match_percentage: number }
}
export interface Workflow {
  workflow_id: string; workflow_type: string; current_state: string; run_status: string; retry_count: number
  error_message?: string | null; created_at: string; updated_at: string; completed_at?: string | null
}
export interface WorkflowDetail extends Workflow {
  context: Record<string, unknown>
  transitions: Array<{ event: string; created_at: string; to_state: string; details: Record<string, string> }>
  status: { completed_stages: string[]; error_message?: string | null }
}
export interface ChatMessage { role: 'user' | 'assistant'; content: string }
export interface Citation { title: string; source_name: string; url: string }
export interface ChatResponse { answer: string; used_model: boolean; conversation_id: string; history: ChatMessage[]; execution?: { status: string; retry_count: number; events: Array<{ event: string; specialist?: string; tool_name?: string }> } | null; citations: Citation[] }
export interface DashboardData {
  analysis: Analysis['analysis']; coverage: Analysis['coverage']; career: Analysis['career']
  roadmap: Roadmap | null; progress: { completed: number; total: number; percent: number }
  roadmap_current: boolean; recommendation: string
  step_counts: { completed: number; in_progress: number; not_started: number }
  latest_workflow: Workflow | null
}
