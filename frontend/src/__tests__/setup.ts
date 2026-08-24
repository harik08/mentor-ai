import '@testing-library/jest-dom/vitest'

// Stub window.matchMedia
Object.defineProperty(window, 'matchMedia', {
  writable: true,
  value: (query: string) => ({
    matches: query.includes('prefers-color-scheme: dark'),
    media: query,
    onchange: null,
    addListener: () => {},
    removeListener: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => false,
  }),
})

// Stub ResizeObserver
class MockResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
window.ResizeObserver = MockResizeObserver

// Stub scrollIntoView and scrollTo
window.HTMLElement.prototype.scrollIntoView = function () {}
window.HTMLElement.prototype.scrollTo = function () {}
window.scrollTo = function () {}


// Stub HTMLMediaElement play and pause
window.HTMLMediaElement.prototype.play = async () => {}
window.HTMLMediaElement.prototype.pause = () => {}

// Stub navigator.mediaDevices
Object.defineProperty(navigator, 'mediaDevices', {
  writable: true,
  value: {
    getUserMedia: async () => ({
      getTracks: () => [{ stop: () => {} }],
    }),
  },
})
