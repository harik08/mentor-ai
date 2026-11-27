import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { WelcomeScreen } from '../components/chat/WelcomeScreen';

describe('Phase F10 — Welcome Screen & Starter Chips', () => {
  it('renders welcome screen with username and starter chips', () => {
    const onSelectChip = vi.fn();
    render(
      <WelcomeScreen
        userName="Hari"
        isTemporary={false}
        onSelectChip={onSelectChip}
      />
    );

    expect(screen.getByText(/What's on your mind, Hari\?/i)).toBeInTheDocument();
    expect(screen.getByText(/Talk it through/i)).toBeInTheDocument();
    expect(screen.getByText(/Who I want to be/i)).toBeInTheDocument();

    const chip = screen.getByText(/Talk it through/i);
    fireEvent.click(chip);

    expect(onSelectChip).toHaveBeenCalledWith("Something is on my mind and I want to talk it through.");
  });

  it('renders temporary chat message when isTemporary is true', () => {
    const onSelectChip = vi.fn();
    render(
      <WelcomeScreen
        userName="Hari"
        isTemporary={true}
        onSelectChip={onSelectChip}
      />
    );

    expect(screen.getByText(/Temporary AI Mentoring/i)).toBeInTheDocument();
    expect(screen.getByText(/Nothing you say here will be saved/i)).toBeInTheDocument();
    expect(screen.queryByText(/Talk it through/i)).not.toBeInTheDocument();
  });
});
