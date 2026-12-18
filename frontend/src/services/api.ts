import type { Account, Analysis, ChatResponse, DashboardData, Profile, Resource, Roadmap, Workflow, WorkflowDetail } from '../types'

const root = import.meta.env.VITE_API_URL ?? '/api'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${root}${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init?.headers },
  })
  if (!response.ok) {
    let detail = `Request failed (${response.status})`
    try { detail = (await response.json()).detail ?? detail } catch { /* response may have no JSON body */ }
    throw new Error(detail)
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export const api = {
  authStatus: (signal?: AbortSignal) => request<{ required: boolean; authenticated: boolean; account: Account | null }>('/auth/status', { signal }),
  register: (body: { full_name?: string; email: string; password: string }) => request<{ account: Account; next: string }>('/auth/register', { method: 'POST', body: JSON.stringify(body) }),
  login: (body: { email: string; password: string }) => request<{ account: Account; next: string }>('/auth/login', { method: 'POST', body: JSON.stringify(body) }),
  updateAccount: (full_name: string) => request<Account>('/auth/account', { method: 'PATCH', body: JSON.stringify({ full_name }) }),
  changePassword: (current_password: string, new_password: string) => request<void>('/auth/password', { method: 'POST', body: JSON.stringify({ current_password, new_password }) }),
  logout: () => request<void>('/auth/logout', { method: 'POST' }),
  health: () => request<{ status: string }>('/health'),
  profiles: (signal?: AbortSignal) => request<Profile[]>('/profiles', { signal }),
  profile: (id: string) => request<Profile>(`/profiles/${id}`),
  createProfile: (body: Pick<Profile, 'target_career' | 'current_skills' | 'experience_level'>) =>
    request<Profile>('/profiles', { method: 'POST', body: JSON.stringify(body) }),
  updateProfile: (id: string, body: Partial<Pick<Profile, 'target_career' | 'current_skills' | 'experience_level'>>) =>
    request<Profile>(`/profiles/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  deleteProfile: (id: string) => request<{ status: string }>(`/profiles/${id}?confirm=DELETE`, { method: 'DELETE' }),
  dashboard: (id: string, signal?: AbortSignal) => request<DashboardData>(`/profiles/${id}/dashboard`, { signal }),
  analysis: (id: string, signal?: AbortSignal) => request<Analysis>(`/profiles/${id}/analysis`, { signal }),
  explainAnalysis: (id: string, workflowId: string) => request<{ answer: string }>(`/profiles/${id}/analysis/explain`, { method: 'POST', body: JSON.stringify({ workflow_id: workflowId }) }),
  roadmap: (id: string, signal?: AbortSignal) => request<Roadmap | null>(`/profiles/${id}/roadmap`, { signal }),
  generateRoadmap: (id: string) => request<Roadmap>(`/profiles/${id}/roadmap`, { method: 'POST' }),
  updateProgress: (id: string, skill: string, status: string, confirm_acquired: boolean) =>
    request<{ profile: Profile; progress: DashboardData['progress']; roadmap: Roadmap }>(`/profiles/${id}/progress`, {
      method: 'PATCH', body: JSON.stringify({ skill, status, confirm_acquired }),
    }),
  resources: (id: string, signal?: AbortSignal) => request<Resource[]>(`/profiles/${id}/resources`, { signal }),
  history: (id: string, signal?: AbortSignal) => request<{ conversation_id: string; messages: ChatResponse['history']; execution: ChatResponse['execution'] }>(`/profiles/${id}/chat/history`, { signal }),
  skillProgress: (id: string, signal?: AbortSignal) => request<Array<{ skill: string; status: string; confirmed_acquired: boolean; updated_at: string }>>(`/profiles/${id}/skill-progress`, { signal }),
  chat: (id: string, message: string, signal?: AbortSignal) => request<ChatResponse>(`/profiles/${id}/chat`, { method: 'POST', body: JSON.stringify({ message }), signal }),
  workflows: (id: string, signal?: AbortSignal) => request<Workflow[]>(`/profiles/${id}/workflows`, { signal }),
  workflow: (id: string, workflowId: string, signal?: AbortSignal) => request<WorkflowDetail>(`/profiles/${id}/workflows/${workflowId}`, { signal }),
  resumeWorkflow: (id: string, workflowId: string) => request<{ status: string; answer?: string }>(`/profiles/${id}/workflows/${workflowId}/resume`, { method: 'POST' }),
  cancelWorkflow: (id: string, workflowId: string) => request<{ status: string }>(`/profiles/${id}/workflows/${workflowId}/cancel`, { method: 'POST' }),
}
