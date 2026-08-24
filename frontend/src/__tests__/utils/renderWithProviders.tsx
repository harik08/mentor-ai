import type { ReactElement, ReactNode, ComponentType } from 'react'
import { render } from '@testing-library/react'
import type { RenderOptions } from '@testing-library/react'

import { StreamProvider } from '../../context/StreamContext'
import { ThemeProvider } from '../../context/ThemeContext'
import { SettingsProvider } from '../../context/SettingsContext'

interface CustomRenderOptions extends Omit<RenderOptions, 'wrapper'> {
  wrapper?: ComponentType<{ children: ReactNode }>
}

export function renderWithProviders(
  ui: ReactElement,
  options?: CustomRenderOptions
) {
  const UserWrapper = options?.wrapper

  const DefaultWrapper = ({ children }: { children: ReactNode }) => (
    <SettingsProvider>
      <ThemeProvider>
        <StreamProvider>
          {UserWrapper ? <UserWrapper>{children}</UserWrapper> : children}
        </StreamProvider>
      </ThemeProvider>
    </SettingsProvider>
  )

  return render(ui, { wrapper: DefaultWrapper, ...options })
}
