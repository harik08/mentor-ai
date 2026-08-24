import type { ReactElement, ReactNode, ComponentType } from 'react'
import { render } from '@testing-library/react'
import type { RenderOptions } from '@testing-library/react'

interface CustomRenderOptions extends Omit<RenderOptions, 'wrapper'> {
  wrapper?: ComponentType<{ children: ReactNode }>
}

export function renderWithProviders(
  ui: ReactElement,
  options?: CustomRenderOptions
) {
  const Wrapper = options?.wrapper || (({ children }: { children: React.ReactNode }) => <>{children}</>)

  return render(ui, { wrapper: Wrapper, ...options })
}
