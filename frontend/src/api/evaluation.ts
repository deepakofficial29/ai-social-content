import { api } from './client'
import type { ApiResponse, EvaluationRun, EvaluationSample } from '../types'

export async function getEvaluationDataset() {
  const { data } = await api.get<ApiResponse<EvaluationSample[]>>('/evaluation/dataset')
  if (!data.success) throw new Error(data.message)
  return data.data || []
}

export async function listEvaluationRuns() {
  const { data } = await api.get<ApiResponse<EvaluationRun[]>>('/evaluation/runs')
  if (!data.success) throw new Error(data.message)
  return data.data || []
}

export async function startEvaluation(provider = 'mock', modelId?: string, live = false) {
  const { data } = await api.post<ApiResponse<EvaluationRun>>('/evaluation/runs', {
    provider,
    model_id: modelId || (provider === 'mock' ? 'mock-v1' : provider),
    platform: 'instagram',
    objective: 'engagement',
    audience: 'general',
    tone: 'friendly',
    language: 'english',
    variant_count: 3,
    live,
  })
  if (!data.success || !data.data) throw new Error(data.message)
  return data.data
}

export async function getRealEvaluationDataset() {
  const { data } = await api.get<ApiResponse<EvaluationSample[]>>('/evaluation/real-dataset')
  if (!data.success) throw new Error(data.message)
  return data.data || []
}

export async function startRealEvaluation(provider = 'mock', modelId?: string, live = false) {
  const { data } = await api.post<ApiResponse<EvaluationRun>>('/evaluation/real-runs', {
    provider,
    model_id: modelId || (provider === 'mock' ? 'mock-v1' : provider),
    platform: 'instagram',
    objective: 'engagement',
    audience: 'general',
    tone: 'friendly',
    language: 'english',
    variant_count: 3,
    live,
  })
  if (!data.success || !data.data) throw new Error(data.message)
  return data.data
}
