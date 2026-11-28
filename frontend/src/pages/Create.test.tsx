import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { uploadMedia } from '../api/media'
import { runUnderstanding } from '../api/evidence'
import Create from './Create'

vi.mock('../api/media', () => ({
  uploadMedia: vi.fn(),
}))
vi.mock('../api/evidence', () => ({
  runUnderstanding: vi.fn(),
}))

describe('Create', () => {
  it('keeps a link to the saved upload when understanding fails', async () => {
    vi.mocked(uploadMedia).mockResolvedValue({
      collection_id: 'saved-collection',
      media: [],
    })
    vi.mocked(runUnderstanding).mockRejectedValue(new Error('Gemini quota exhausted'))

    render(
      <MemoryRouter>
        <Create />
      </MemoryRouter>,
    )

    const input = document.querySelector('input[type="file"]')
    if (!input) throw new Error('Expected the media file input')
    fireEvent.change(input, {
      target: { files: [new File(['audio'], 'clip.wav', { type: 'audio/wav' })] },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Upload and build evidence' }))

    const retryLink = await screen.findByRole('link', {
      name: 'Review uploaded media and retry understanding',
    })
    expect(retryLink).toHaveAttribute('href', '/evidence/saved-collection')
    await waitFor(() => expect(runUnderstanding).toHaveBeenCalledWith('saved-collection'))
  })
})
