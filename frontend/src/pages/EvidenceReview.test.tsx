import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { getEvidence, rebuildEvidence } from '../api/evidence'
import type { EvidencePackage } from '../types'
import EvidenceReview from './EvidenceReview'

vi.mock('../api/evidence', () => ({
  getEvidence: vi.fn(),
  rebuildEvidence: vi.fn(),
}))

const failedPackage: EvidencePackage = {
  package_id: 'package-1',
  schema_version: '1',
  collection_id: 'saved-collection',
  collection_type: 'video',
  asset_ids: ['saved-asset'],
  evidence_items: [],
  cross_modal_relationships: [],
  conflicts: [],
  processing_status: 'failed',
  warnings: [],
  errors: [],
  provider_failures: [{
    modality: 'audio_transcription',
    provider: 'gemini',
    model_id: 'gemini-3.8-flash',
    http_status: 429,
    category: 'quota_exhausted',
    retryable: false,
    message: 'Daily quota exhausted.',
  }],
  providers_used: ['gemini'],
}

describe('EvidenceReview', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(getEvidence).mockResolvedValue(failedPackage)
    vi.mocked(rebuildEvidence).mockResolvedValue(failedPackage)
  })

  it('shows modality-specific provider failures and retries the stored collection', async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={['/evidence/saved-collection']}>
          <Routes>
            <Route path="/evidence/:collectionId" element={<EvidenceReview />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    )

    const modality = await screen.findByText('audio transcription')
    const failure = modality.closest('li')
    expect(failure).toHaveTextContent('Daily quota exhausted.')
    expect(failure).toHaveTextContent('HTTP 429')
    expect(failure).toHaveTextContent('quota_exhausted')
    fireEvent.click(screen.getByRole('button', { name: 'Retry understanding' }))
    await waitFor(() => expect(rebuildEvidence).toHaveBeenCalledWith('saved-collection'))
  })
})
