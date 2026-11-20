import { describe, it, expect, beforeEach, vi } from 'vitest'
import { screen } from '@testing-library/react'
import { renderWithProviders } from './utils/renderWithProviders'
import App from '../App'

describe('App Smoke Test', () => {
  beforeEach(() => {
    localStorage.clear()
    localStorage.setItem('mentor_authenticated', 'true')

    global.fetch = vi.fn().mockImplementation((url: string) => {
      if (url.includes('/api/auth/session')) return Promise.resolve({ ok: true, json: async () => ({ authenticated: true }) } as Response);
      if (typeof url === 'string' && url.includes('/api/sessions')) {
        return Promise.resolve({
          ok: true,
          json: () => Promise.resolve([]),
        } as Response)
      }
      return Promise.resolve({
        ok: true,
        json: () => Promise.resolve({}),
      } as Response)
    })
  })

  it('renders composer textarea and sidebar new chat button', async () => {
    renderWithProviders(<App />)

    // Check that the composer input area is rendered
    const textarea = await screen.findByPlaceholderText(/message/i)
    expect(textarea).toBeInTheDocument()

    // Check that the New Chat button is rendered
    const newChatBtns = screen.getAllByText(/New Chat/i)
    expect(newChatBtns.length).toBeGreaterThanOrEqual(1)
  })
})
