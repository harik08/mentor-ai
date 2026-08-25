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
    expect(screen.getByText(/Structure today's focus/i)).toBeInTheDocument();
    expect(screen.getByText(/Review focus goals/i)).toBeInTheDocument();

    const chip = screen.getByText(/Structure today's focus/i);
    fireEvent.click(chip);

    expect(onSelectChip).toHaveBeenCalledWith("Help me structure my main focus goals for today.");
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
    expect(screen.queryByText(/Structure today's focus/i)).not.toBeInTheDocument();
  });
});
